package agent

import (
	"context"
	"fc-pass.local/fc-pass/internal/ddns"
	pb "fc-pass.local/fc-pass/internal/protocol"
	"time"
)

// Status reports measure public egress independently of the addresses selected for DNS records.
func (e *Engine) configurePublicIP(enabled bool) {
	if enabled == (e.publicIPCancel != nil) {
		return
	}
	if e.publicIPCancel != nil {
		e.publicIPCancel()
		e.publicIPCancel = nil
	}
	e.publicIP.Store(nil)
	if !enabled {
		return
	}
	ctx, cancel := context.WithCancel(context.Background())
	e.publicIPCancel = cancel
	e.wg.Add(1)
	go func() {
		defer e.wg.Done()
		client := e.ddnsClient()
		defer client.Close()
		cfg := ddns.DefaultConfig()
		for ctx.Err() == nil {
			cycle, finish := context.WithTimeout(ctx, 15*time.Second)
			v4Result := make(chan string, 1)
			go func() { v4, _ := client.Address(cycle, cfg.IPv4URL, false); v4Result <- v4 }()
			v6, _ := client.Address(cycle, cfg.IPv6URL, true)
			v4 := <-v4Result
			finish()
			e.mu.Lock()
			if ctx.Err() == nil && !e.closed {
				e.publicIP.Store(&pb.PublicIPStatus{Ipv4: v4, Ipv6: v6, CheckedUnix: time.Now().Unix()})
			}
			e.mu.Unlock()
			select {
			case <-ctx.Done():
				return
			case <-time.After(time.Minute):
			case <-e.publicIPWake:
			}
		}
	}()
}
