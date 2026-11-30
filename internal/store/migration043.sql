ALTER TABLE rules ALTER COLUMN node_id DROP NOT NULL;
ALTER TABLE rules ADD COLUMN ingress_group_id bigint REFERENCES node_groups(id);
ALTER TABLE rules ADD CHECK (num_nonnulls(node_id,ingress_group_id)=1);
ALTER TABLE rules ADD CHECK (ingress_group_id IS NULL OR
 (egress_group_id IS NULL AND egress_node_id IS NULL AND tls_inbound_id IS NULL));
ALTER TABLE rules DROP CONSTRAINT rules_protocol_check;
ALTER TABLE rules ADD CHECK (protocol IN ('tcp','udp') OR
 (protocol='tcp_udp' AND ingress_group_id IS NOT NULL));
CREATE INDEX rules_ingress_group ON rules(ingress_group_id) WHERE ingress_group_id IS NOT NULL;

CREATE FUNCTION ingress_members(owner_id bigint, group_key bigint, transport text)
RETURNS SETOF nodes LANGUAGE sql STABLE AS $$
 SELECT n.* FROM user_node_groups ug
 JOIN node_groups g ON g.id=ug.group_id AND g.enabled
 JOIN node_group_members m ON m.group_id=g.id AND m.role<>'disabled'
 JOIN nodes n ON n.id=m.node_id AND n.enabled AND n.ingress_enabled AND n.allow_direct
 JOIN user_nodes un ON un.node_id=n.id AND un.user_id=ug.user_id
 WHERE ug.user_id=owner_id AND g.id=group_key
 AND (transport='tcp' OR NOT n.deny_udp_ingress_creation)
 AND (transport='udp' OR NOT n.tls_inbound_only)
$$;

CREATE FUNCTION ingress_port_issue(n nodes, transport text, port_num integer, own_rule bigint)
RETURNS text LANGUAGE sql STABLE AS $$
 SELECT CASE WHEN port_num NOT BETWEEN n.port_min AND n.port_max THEN '超出端口范围'
 WHEN n.tunnel_exit_enabled AND n.tunnel_listen_port=port_num AND
 (transport='tcp_udp' OR n.tunnel_protocol='tls_h3' OR
 (transport='udp')=(n.tunnel_protocol IN ('plain_udp','dtls_udp','random_udp'))) THEN '隧道监听端口冲突'
 ELSE (SELECT CASE WHEN rule_id IS NULL THEN '共享 TLS 端口冲突' ELSE '端口已由规则 #'||rule_id||' 占用' END
 FROM rule_ports WHERE node_id=n.id AND listen_port=port_num AND rule_id IS DISTINCT FROM own_rule
 AND (transport='tcp_udp' OR protocol=transport) ORDER BY protocol LIMIT 1) END
$$;

CREATE OR REPLACE FUNCTION reserve_rule_ports() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 IF TG_OP='UPDATE' AND NEW.ingress_group_id IS NOT NULL AND NEW.ingress_group_id=OLD.ingress_group_id
 AND NEW.listen_port=OLD.listen_port AND NEW.protocol=OLD.protocol THEN
  RETURN NEW;
 END IF;
 DELETE FROM rule_ports WHERE rule_id=NEW.id;
 IF NEW.node_id IS NOT NULL AND NEW.tls_inbound_id IS NULL THEN
  INSERT INTO rule_ports(node_id,protocol,listen_port,rule_id) VALUES(NEW.node_id,NEW.protocol,NEW.listen_port,NEW.id);
 END IF;
 RETURN NEW;
END $$;

ALTER TABLE rule_ports ADD COLUMN assigned_revision bigint NOT NULL DEFAULT 0;

-- Keep reservations of healthy members. Conflicts on newly joined members are
-- retried at the next configuration revision without displacing an existing rule.
CREATE FUNCTION reconcile_ingress_groups(rev bigint) RETURNS void LANGUAGE plpgsql AS $$
DECLARE member record;
BEGIN
 DELETE FROM rule_ports p USING rules r WHERE p.rule_id=r.id AND r.ingress_group_id IS NOT NULL
 AND NOT EXISTS (SELECT 1 FROM ingress_members(r.user_id,r.ingress_group_id,r.protocol) n
 WHERE n.id=p.node_id AND ingress_port_issue(n,r.protocol,r.listen_port,r.id) IS NULL);
 FOR member IN SELECT r.id,r.user_id,r.protocol,r.listen_port,n AS host
 FROM rules r CROSS JOIN LATERAL ingress_members(r.user_id,r.ingress_group_id,r.protocol) n
 WHERE r.ingress_group_id IS NOT NULL AND NOT EXISTS
 (SELECT 1 FROM rule_ports p WHERE p.rule_id=r.id AND p.node_id=n.id)
 ORDER BY r.id,n.id LOOP
  IF ingress_port_issue(member.host,member.protocol,member.listen_port,member.id) IS NULL THEN
   INSERT INTO rule_ports(node_id,protocol,listen_port,rule_id,assigned_revision)
    SELECT (member.host).id,network,member.listen_port,member.id,rev
    FROM unnest(ARRAY['tcp','udp']) network WHERE member.protocol IN (network,'tcp_udp');
   INSERT INTO rule_usage(node_id,rule_id,user_id) VALUES((member.host).id,member.id,member.user_id) ON CONFLICT DO NOTHING;
  END IF;
 END LOOP;
END $$;
CREATE FUNCTION sync_ingress_revision() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
 PERFORM reconcile_ingress_groups(NEW.value);
 RETURN NEW;
END $$;
CREATE TRIGGER sync_ingress_revision AFTER UPDATE OF value ON revision
 FOR EACH ROW EXECUTE FUNCTION sync_ingress_revision();
INSERT INTO schema_version VALUES(43);
