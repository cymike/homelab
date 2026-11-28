#!/bin/bash
# DHCP health check for the isolated lab net (10.11.175.0/24).
# Run as root on kubebase. Verifies isc-dhcp-server answers a real discover.
# Server-side proof: tcpdump watches for a reply leaving kubebase in answer to
# a dhclient discover from a throwaway macvlan interface. A same-host client
# cannot receive unicast replies back through the switch (no hairpinning), so
# we watch the reply on the wire instead of the client receiving it.
# Output contract: "OK ..." (exit 0) or "FAIL ..." (exit 1).
set -u
CAPTURE=/tmp/dhcp-mon.txt
rm -f "$CAPTURE"
if ! systemctl is-active -q isc-dhcp-server; then
  echo "FAIL isc-dhcp-server is not active"
  exit 1
fi
ip link add link ens4 name dhcp-mon type macvlan mode bridge 2>/dev/null
ip link set dhcp-mon up
timeout 20 tcpdump -i ens4 -n -l port 67 or port 68 > "$CAPTURE" 2>/dev/null &
sleep 2
timeout 15 dhclient -v -1 dhcp-mon 2>/dev/null | grep -q DHCPDISCOVER
sleep 4
ip link del dhcp-mon 2>/dev/null
if grep -q "10.11.175.130.67 >" "$CAPTURE"; then
  echo "OK isc-dhcp-server answered a DHCP discover"
  exit 0
else
  echo "FAIL no DHCP reply from 10.11.175.130 (service up but not answering)"
  exit 1
fi
