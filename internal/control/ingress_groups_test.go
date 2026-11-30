package control

import (
	"context"
	"encoding/json"
	"fmt"
	"testing"

	pb "fc-pass.local/fc-pass/internal/protocol"
)

func TestGroupIngressLifecycle(t *testing.T) {
	f := newSecurityFixture(t)
	ctx := context.Background()
	addNode := func() int64 {
		t.Helper()
		var id int64
		if err := f.p.QueryRow(ctx, "INSERT INTO nodes(name,token_hash,port_min,port_max) VALUES($1,$2,31000,31002) RETURNING id", Secret(), Secret()).Scan(&id); err != nil {
			t.Fatal(err)
		}
		t.Cleanup(func() {
			f.p.Exec(ctx, "DELETE FROM grants WHERE node_id=$1", id)
			f.p.Exec(ctx, "DELETE FROM rule_usage WHERE node_id=$1", id)
			f.p.Exec(ctx, "DELETE FROM nodes WHERE id=$1", id)
		})
		return id
	}
	a, b, c := addNode(), addNode(), addNode()
	group := testAuthorize(t, f.p, f.user, a)
	exec := func(sql string, args ...any) {
		t.Helper()
		if _, err := f.p.Exec(ctx, sql, args...); err != nil {
			t.Fatal(err)
		}
	}
	join := func(id int64) {
		exec("INSERT INTO node_group_members(group_id,node_id) VALUES($1,$2)", group, id)
		exec("UPDATE revision SET value=value+1")
	}
	join(b)
	rule := RuleInput{IngressGroupID: group, Protocol: "tcp_udp", Targets: []string{"127.0.0.1:4000"}, Enabled: true}
	securityStatus(t, f.request(f.other, "rules", "POST", rule), 400)
	create := func(in RuleInput) int64 {
		t.Helper()
		w := f.request(f.user, "rules", "POST", in)
		securityStatus(t, w, 200)
		var result struct{ ID int64 }
		if err := json.Unmarshal(w.Body.Bytes(), &result); err != nil {
			t.Fatal(err)
		}
		return result.ID
	}
	rid := create(rule)
	t.Cleanup(func() { exec("DELETE FROM rules WHERE id=$1", rid) })
	var port int
	if err := f.p.QueryRow(ctx, "SELECT listen_port FROM rules WHERE id=$1", rid).Scan(&port); err != nil {
		t.Fatal(err)
	}
	rule.ListenPort = port
	securityStatus(t, f.request(f.user, "rules", "POST", rule), 400)
	instance := map[int64]string{}
	check := func(id int64, present bool) {
		t.Helper()
		if instance[id] == "" {
			instance[id] = Secret()
		}
		out, err := (&StreamServer{Server: f.s}).exchange(ctx, f.p, id, &pb.AgentMessage{InstanceId: instance[id], ProtocolVersion: 34})
		if err != nil {
			t.Fatal(err)
		}
		for _, r := range out.Rules {
			if r.Id == rid {
				if !present || !r.Enabled || int(r.ListenPort) != port || r.Protocol != "tcp_udp" {
					t.Fatalf("unexpected member rule: %v", r)
				}
				return
			}
		}
		if present {
			t.Fatalf("node %d missing group rule", id)
		}
	}
	check(a, true)
	check(b, true)
	healthy := create(RuleInput{NodeID: a, Protocol: "tcp", Targets: rule.Targets, Enabled: true})
	t.Cleanup(func() { exec("DELETE FROM rules WHERE id=$1", healthy) })
	report := &pb.AgentMessage{InstanceId: instance[a], ProtocolVersion: 34}
	stream := &StreamServer{Server: f.s}
	cfg, err := stream.exchange(ctx, f.p, a, report)
	if err != nil {
		t.Fatal(err)
	}
	problem := fmt.Sprintf("UDP rule %d: listen udp :%d: bind: address already in use", rid, port)
	assertReport := func(message string, sent int64, wantHealthy, wantGroup string) {
		t.Helper()
		report.Error = message
		if _, err := stream.exchangeReport(ctx, f.p, a, report, "", sent); err != nil {
			t.Fatal(err)
		}
		w := f.request(f.user, "rules", "GET", nil)
		securityStatus(t, w, 200)
		var rules []struct {
			ID      int64
			Status  string
			Error   string `json:"sync_error"`
			Members []struct {
				ID            int64
				Status, Error string
			} `json:"ingress_members"`
		}
		if err := json.Unmarshal(w.Body.Bytes(), &rules); err != nil {
			t.Fatal(err)
		}
		var matched int
		for _, r := range rules {
			if r.ID == healthy {
				matched++
				if r.Status != wantHealthy || r.Error == problem {
					t.Fatalf("healthy rule: %+v", r)
				}
			}
			if r.ID == rid {
				for _, m := range r.Members {
					if m.ID == a {
						matched++
						if m.Status != wantGroup || message == problem && m.Error != problem {
							t.Fatalf("member: %+v", m)
						}
					}
				}
			}
		}
		if matched != 2 {
			t.Fatalf("missing status rows: %d", matched)
		}
	}
	assertReport(problem, 0, "pending", "failed")
	assertReport(problem, cfg.Revision, "active", "failed")
	assertReport("tunnel: unavailable", cfg.Revision, "failed", "failed")
	report.AppliedRevision = cfg.Revision
	assertReport("", cfg.Revision, "active", "active")
	testAuthorize(t, f.p, f.user, c)
	blocker := create(RuleInput{NodeID: c, ListenPort: port, Protocol: "udp", Targets: rule.Targets, Enabled: true})
	join(c)
	check(c, false)
	check(a, true)
	w := f.request(f.user, "rules", "GET", nil)
	securityStatus(t, w, 200)
	var list []struct {
		ID      int64
		Members []struct{ Status string } `json:"ingress_members"`
	}
	if err := json.Unmarshal(w.Body.Bytes(), &list); err != nil {
		t.Fatal(err)
	}
	found := false
	for _, r := range list {
		if r.ID == rid && len(r.Members) == 3 {
			for _, m := range r.Members {
				found = found || m.Status == "port_conflict"
			}
		}
	}
	if !found {
		t.Fatalf("missing member conflict: %s", w.Body.String())
	}
	securityStatus(t, f.request(f.user, fmt.Sprintf("rules/%d", blocker), "DELETE", nil), 200)
	check(c, true)
	retry := BatchInput{Action: "retry_member", IDs: []int64{rid}, NodeID: c}
	securityStatus(t, f.request(f.other, "rules/batch", "POST", retry), 403)
	securityStatus(t, f.request(f.user, "rules/batch", "POST", retry), 200)
	rule.Name = "new target"
	rule.Targets = []string{"127.0.0.1:4999"}
	securityStatus(t, f.request(f.user, fmt.Sprintf("rules/%d", rid), "PUT", rule), 200)
	var listeners, usage int
	if err := f.p.QueryRow(ctx, `SELECT (SELECT count(*) FROM rule_ports WHERE rule_id=$1),
 (SELECT count(*) FROM rule_usage WHERE rule_id=$1)`, rid).Scan(&listeners, &usage); err != nil || listeners != 6 || usage != 3 {
		t.Fatalf("listeners=%d usage records=%d err=%v", listeners, usage, err)
	}
	exec("DELETE FROM node_group_members WHERE group_id=$1 AND node_id=$2", group, a)
	exec("UPDATE revision SET value=value+1")
	check(a, false)
	exec("DELETE FROM user_node_groups WHERE group_id=$1 AND user_id=$2", group, f.user)
	exec("UPDATE revision SET value=value+1")
	check(b, false)
	check(c, false)
}
