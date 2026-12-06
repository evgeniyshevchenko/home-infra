# 2026-12-06 13:26:36 by RouterOS 7.24.7
# software id = <REDACTED>
#
# model = RB952Ui-5ac2nD
# serial number = <REDACTED>
/interface bridge
add admin-mac=<REDACTED-MAC> auto-mac=no comment=defconf frame-types=\
    admit-only-vlan-tagged name=bridge vlan-filtering=yes
/interface vlan
add comment=Lab interface=bridge name=vlan60-lab vlan-id=60
add comment=Management interface=bridge name=vlan99-management vlan-id=99
/interface list
add comment=defconf name=WAN
add comment=defconf name=LAN
add comment="All internal VLAN interfaces" name=VLAN-LAN
add comment="Management VLAN" name=MGMT
/interface wireless security-profiles
set [ find default=yes ] supplicant-identity=MikroTik
add authentication-types=wpa2-psk mode=dynamic-keys name=homelab-security \
    supplicant-identity=MikroTik
add authentication-types=wpa2-psk mode=dynamic-keys name=management-security \
    supplicant-identity=MikroTik
/interface wireless
set [ find default-name=wlan1 ] band=2ghz-b/g/n country=poland disabled=no \
    distance=indoors frequency=2437 mode=ap-bridge security-profile=\
    homelab-security ssid=Zeon-Lab wireless-protocol=802.11
set [ find default-name=wlan2 ] band=5ghz-a/n/ac channel-width=\
    20/40/80mhz-XXXX country=poland disabled=no distance=indoors frequency=\
    auto mode=ap-bridge security-profile=homelab-security ssid=Zeon-Lab \
    wireless-protocol=802.11
add disabled=no mac-address=<REDACTED-MAC> master-interface=wlan1 name=\
    wlan-mgmt security-profile=management-security ssid=Zeon-Management \
    wps-mode=disabled
/ip pool
add name=pool60-lab ranges=10.69.60.100-10.69.60.199
/ip dhcp-server
add address-pool=pool60-lab interface=vlan60-lab lease-time=1d name=\
    dhcp60-lab
/disk settings
set auto-media-interface=bridge
/interface bridge port
add bridge=bridge comment=defconf frame-types=\
    admit-only-untagged-and-priority-tagged interface=ether2 pvid=60
add bridge=bridge comment=defconf frame-types=\
    admit-only-untagged-and-priority-tagged interface=ether3 pvid=60
add bridge=bridge comment=defconf frame-types=\
    admit-only-untagged-and-priority-tagged interface=ether4 pvid=60
add bridge=bridge comment=defconf frame-types=\
    admit-only-untagged-and-priority-tagged interface=ether5 pvid=60
add bridge=bridge comment=defconf frame-types=\
    admit-only-untagged-and-priority-tagged interface=wlan1 pvid=60
add bridge=bridge comment=defconf frame-types=\
    admit-only-untagged-and-priority-tagged interface=wlan2 pvid=60
add bridge=bridge comment="Uplink to hex" frame-types=admit-only-vlan-tagged \
    interface=ether1
add bridge=bridge frame-types=admit-only-untagged-and-priority-tagged \
    interface=wlan-mgmt pvid=99
/ip neighbor discovery-settings
set discover-interface-list=MGMT
/ip settings
set ip-forward=no send-redirects=no
/ipv6 settings
set accept-redirects=no accept-router-advertisements=no forward=no
/interface bridge vlan
add bridge=bridge comment=Lab tagged=bridge,ether1 untagged=\
    ether2,ether3,ether4,ether5,wlan1,wlan2 vlan-ids=60
add bridge=bridge comment=Management tagged=bridge,ether1 untagged=wlan-mgmt \
    vlan-ids=99
/interface list member
add interface=vlan60-lab list=VLAN-LAN
add interface=vlan99-management list=VLAN-LAN
add interface=vlan99-management list=MGMT
/ip address
add address=10.69.60.2/24 comment="Lab DHCP server" interface=vlan60-lab \
    network=10.69.60.0
add address=10.69.99.2/24 comment=Management interface=vlan99-management \
    network=10.69.99.0
/ip dhcp-server network
add address=10.69.60.0/24 comment="Lab network" dns-server=10.69.60.1 \
    gateway=10.69.60.1
/ip dns
set servers=10.69.99.1
/ip firewall filter
add action=jump chain=input comment="Dispatch: VLAN input" in-interface-list=\
    VLAN-LAN jump-target=VLAN-INPUT
add action=accept chain=input comment=\
    "defconf: accept established,related,untracked" connection-state=\
    established,related,untracked disabled=yes
add action=drop chain=input comment="defconf: drop invalid" connection-state=\
    invalid disabled=yes
add action=accept chain=input comment="defconf: accept ICMP" disabled=yes \
    protocol=icmp
add action=accept chain=input comment=\
    "defconf: accept to local loopback (for CAPsMAN)" disabled=yes \
    dst-address=127.0.0.1 in-interface=lo src-address=127.0.0.1
add action=drop chain=input comment="defconf: drop all not coming from LAN" \
    disabled=yes in-interface-list=!LAN
add action=drop chain=forward comment="FORWARD: deny all routing"
add action=accept chain=forward comment="defconf: accept in ipsec policy" \
    disabled=yes ipsec-policy=in,ipsec
add action=accept chain=forward comment="defconf: accept out ipsec policy" \
    disabled=yes ipsec-policy=out,ipsec
add action=fasttrack-connection chain=forward comment="defconf: fasttrack" \
    connection-state=established,related disabled=yes
add action=accept chain=forward comment=\
    "defconf: accept established,related, untracked" connection-state=\
    established,related,untracked disabled=yes
add action=drop chain=forward comment="defconf: drop invalid" \
    connection-state=invalid disabled=yes
add action=drop chain=forward comment=\
    "defconf: drop all from WAN not DSTNATed" connection-nat-state=!dstnat \
    disabled=yes in-interface-list=WAN
add action=drop chain=VLAN-INPUT comment="INPUT: drop invalid" \
    connection-state=invalid
add action=accept chain=VLAN-INPUT comment="INPUT: allow initial Lab DHCP" \
    dst-address=255.255.255.255 dst-port=67 in-interface=vlan60-lab protocol=\
    udp src-address=0.0.0.0 src-port=68
add action=accept chain=VLAN-INPUT comment=\
    "INPUT: allow established and related" connection-state=\
    established,related
add action=drop chain=VLAN-INPUT comment="Anti-spoof: Lab" in-interface=\
    vlan60-lab src-address=!10.69.60.0/24
add action=drop chain=VLAN-INPUT comment="Anti-spoof: Management" \
    in-interface=vlan99-management src-address=!10.69.99.0/24
add action=accept chain=VLAN-INPUT comment="INPUT: allow Lab DHCP renewal" \
    dst-port=67 in-interface=vlan60-lab protocol=udp src-port=68
add action=accept chain=VLAN-INPUT comment="INPUT: allow ICMP" \
    in-interface-list=VLAN-LAN protocol=icmp
add action=accept chain=VLAN-INPUT comment=\
    "INPUT: allow management SSH and WinBox" dst-port=22,8291 \
    in-interface-list=MGMT protocol=tcp
add action=drop chain=VLAN-INPUT comment="INPUT: default deny"
add action=drop chain=input comment="INPUT: drop invalid" connection-state=\
    invalid
add action=accept chain=input comment="INPUT: allow established and related" \
    connection-state=established,related
add action=drop chain=input comment="INPUT: default deny non-VLAN"
/ip route
add comment="Management gateway" distance=1 dst-address=0.0.0.0/0 gateway=\
    10.69.99.1
/ip service
set ftp disabled=yes
set ssh available-from=10.69.99.0/24
set telnet disabled=yes
set www disabled=yes
set reverse-proxy disabled=yes
set winbox available-from=10.69.99.0/24
set api disabled=yes
set api-ssl disabled=yes
/ip ssh
set password-authentication=no strong-crypto=yes
/ipv6 firewall address-list
add address=::/128 comment="defconf: unspecified address" list=bad_ipv6
add address=::1/128 comment="defconf: lo" list=bad_ipv6
add address=fec0::/10 comment="defconf: site-local" list=bad_ipv6
add address=::ffff:0.0.0.0/96 comment="defconf: ipv4-mapped" list=bad_ipv6
add address=::/96 comment="defconf: ipv4 compat" list=bad_ipv6
add address=100::/64 comment="defconf: discard only " list=bad_ipv6
add address=2001:db8::/32 comment="defconf: documentation" list=bad_ipv6
add address=2001:10::/28 comment="defconf: ORCHID" list=bad_ipv6
add address=3ffe::/16 comment="defconf: 6bone" list=bad_ipv6
/ipv6 firewall filter
add action=drop chain=input comment="IPv6: drop invalid" connection-state=\
    invalid
add action=accept chain=input comment="IPv6: allow ICMPv6" protocol=icmpv6
add action=drop chain=input comment="IPv6: default deny input"
add action=accept chain=input comment=\
    "defconf: accept established,related,untracked" connection-state=\
    established,related,untracked disabled=yes
add action=drop chain=input comment="defconf: drop invalid" connection-state=\
    invalid disabled=yes
add action=accept chain=input comment="defconf: accept ICMPv6" disabled=yes \
    protocol=icmpv6
add action=accept chain=input comment="defconf: accept UDP traceroute" \
    disabled=yes dst-port=33434-33534 protocol=udp
add action=accept chain=input comment=\
    "defconf: accept DHCPv6-Client prefix delegation." disabled=yes dst-port=\
    546 protocol=udp src-address=fe80::/10
add action=accept chain=input comment="defconf: accept IKE" disabled=yes \
    dst-port=500,4500 protocol=udp
add action=accept chain=input comment="defconf: accept ipsec AH" disabled=yes \
    protocol=ipsec-ah
add action=accept chain=input comment="defconf: accept ipsec ESP" disabled=\
    yes protocol=ipsec-esp
add action=accept chain=input comment=\
    "defconf: accept all that matches ipsec policy" disabled=yes \
    ipsec-policy=in,ipsec
add action=drop chain=input comment=\
    "defconf: drop everything else not coming from LAN" disabled=yes \
    in-interface-list=!LAN
add action=drop chain=forward comment="IPv6: deny all forwarding"
add action=fasttrack-connection chain=forward comment="defconf: fasttrack6" \
    connection-state=established,related disabled=yes
add action=accept chain=forward comment=\
    "defconf: accept established,related,untracked" connection-state=\
    established,related,untracked disabled=yes
add action=drop chain=forward comment="defconf: drop invalid" \
    connection-state=invalid disabled=yes
add action=drop chain=forward comment=\
    "defconf: drop packets with bad src ipv6" disabled=yes src-address-list=\
    bad_ipv6
add action=drop chain=forward comment=\
    "defconf: drop packets with bad dst ipv6" disabled=yes dst-address-list=\
    bad_ipv6
add action=drop chain=forward comment="defconf: rfc4890 drop hop-limit=1" \
    disabled=yes hop-limit=equal:1 protocol=icmpv6
add action=accept chain=forward comment="defconf: accept ICMPv6" disabled=yes \
    protocol=icmpv6
add action=accept chain=forward comment="defconf: accept HIP" disabled=yes \
    protocol=139
add action=accept chain=forward comment="defconf: accept IKE" disabled=yes \
    dst-port=500,4500 protocol=udp
add action=accept chain=forward comment="defconf: accept ipsec AH" disabled=\
    yes protocol=ipsec-ah
add action=accept chain=forward comment="defconf: accept ipsec ESP" disabled=\
    yes protocol=ipsec-esp
add action=accept chain=forward comment=\
    "defconf: accept all that matches ipsec policy" disabled=yes \
    ipsec-policy=in,ipsec
add action=drop chain=forward comment=\
    "defconf: drop everything else not coming from LAN" disabled=yes \
    in-interface-list=!LAN
/system clock
set time-zone-autodetect=no time-zone-name=Europe/Warsaw
/system identity
set name=hap
/system ntp client
set enabled=yes
/system ntp client servers
add address=0.pl.pool.ntp.org
add address=1.pl.pool.ntp.org
/system package update
set channel=long-term
/tool bandwidth-server
set enabled=no
/tool mac-server
set allowed-interface-list=none
/tool mac-server mac-winbox
set allowed-interface-list=MGMT
/tool mac-server ping
set enabled=no
