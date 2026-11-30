package control

import (
	pb "fc-pass.local/fc-pass/internal/protocol"
	"fc-pass.local/fc-pass/internal/tunnel"
)

func encryptedWireRequired(protocol string, padding, mux bool) bool {
	return tunnel.Random(protocol) || protocol == "dtls_udp" || protocol == "tls_tcp" && padding && mux
}

func encryptedRuleSupported(rule *pb.Rule, ingress, exit int32) bool {
	return !encryptedWireRequired(rule.TunnelProtocol, rule.Tls.GetPaddingEnabled(), rule.Mux.GetEnabled()) || ingress >= pb.EncryptedTunnelVersion && exit >= pb.EncryptedTunnelVersion
}
