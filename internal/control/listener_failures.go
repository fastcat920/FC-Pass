package control

import (
	"encoding/json"
	"strconv"
	"strings"
)

// Current and older Agents emit one of these prefixes per rule. Split the
// complete report before truncating the node dashboard summary. Unknown or
// excessively large reports retain the conservative node-level status.
func listenerFailures(report string) json.RawMessage {
	if report == "" || len(report) > 1<<20 {
		return nil
	}
	items := map[string][]string{}
	for _, item := range strings.Split(report, "; ") {
		prefix, detail, ok := strings.Cut(item, ": ")
		if !ok || detail == "" {
			return nil
		}
		if strings.HasPrefix(prefix, "UDP ") {
			prefix = strings.TrimPrefix(prefix, "UDP ")
		} else {
			prefix = strings.TrimPrefix(prefix, "TLS ")
		}
		idText, ok := strings.CutPrefix(prefix, "rule ")
		id, err := strconv.ParseInt(idText, 10, 64)
		if !ok || err != nil || id <= 0 || strconv.FormatInt(id, 10) != idText {
			return nil
		}
		items[idText] = append(items[idText], item)
	}
	failures := make(map[string]string, len(items))
	for id, messages := range items {
		failures[id] = strings.Join(messages, "; ")
	}
	data, _ := json.Marshal(failures)
	return data
}
