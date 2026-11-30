package control

import (
	"context"
	"errors"
	"fmt"

	"github.com/jackc/pgx/v5"
)

func allocateGroupPort(ctx context.Context, tx pgx.Tx, in *RuleInput, id int64) error {
	var low, high int
	err := tx.QueryRow(ctx, `SELECT COALESCE(max(port_min),0),COALESCE(min(port_max),0)
 FROM ingress_members($1,$2,$3)`, in.UserID, in.IngressGroupID, in.Protocol).Scan(&low, &high)
	if err != nil {
		return err
	}
	if low == 0 {
		return errors.New("该分组没有已授权且允许当前协议直转的入口")
	}
	if in.ListenPort == 0 {
		err = tx.QueryRow(ctx, `WITH members AS MATERIALIZED (SELECT * FROM ingress_members($1,$2,$3)),
 blocked AS (
 SELECT p.listen_port FROM rule_ports p JOIN members m ON m.id=p.node_id
 WHERE p.rule_id IS DISTINCT FROM $4 AND ($3='tcp_udp' OR p.protocol=$3)
 UNION ALL
 SELECT tunnel_listen_port FROM members WHERE tunnel_exit_enabled AND
 ($3='tcp_udp' OR tunnel_protocol='tls_h3' OR ($3='udp')=(tunnel_protocol IN ('plain_udp','dtls_udp','random_udp')))
 )
 SELECT p FROM generate_series($5::integer,$6::integer) p
 WHERE NOT EXISTS (SELECT 1 FROM blocked WHERE listen_port=p)
 ORDER BY random() LIMIT 1`, in.UserID, in.IngressGroupID, in.Protocol, id, low, high).Scan(&in.ListenPort)
		if errors.Is(err, pgx.ErrNoRows) {
			return errors.New("分组成员没有共同可用的监听端口")
		}
		return err
	}
	var conflict string
	err = tx.QueryRow(ctx, `SELECT COALESCE(string_agg(n.name||'：'||ingress_port_issue(n,$3,$5,$4),'；' ORDER BY n.id),'')
 FROM ingress_members($1,$2,$3) n`, in.UserID, in.IngressGroupID, in.Protocol, id, in.ListenPort).Scan(&conflict)
	if err == nil && conflict != "" {
		return fmt.Errorf("端口 %d 无法部署：%s", in.ListenPort, conflict)
	}
	return err
}
