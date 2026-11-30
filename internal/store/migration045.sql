CREATE TABLE node_exit_addresses (
 node_id bigint PRIMARY KEY REFERENCES nodes(id) ON DELETE CASCADE,
 sampled_unix bigint NOT NULL,
 received_at timestamptz NOT NULL DEFAULT now(),
 ipv4 text NOT NULL,
 ipv6 text NOT NULL
);
INSERT INTO schema_version VALUES(45);
