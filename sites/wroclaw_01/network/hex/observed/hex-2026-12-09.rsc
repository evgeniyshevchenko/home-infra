# 2026-12-09 13:31:51 by RouterOS 7.24.7
# software id = <REDACTED>
#
# model = E50UG
# serial number = <REDACTED>
/interface bridge
add admin-mac=<REDACTED-MAC> auto-mac=no comment=defconf frame-types=\
    admit-only-vlan-tagged name=bridge vlan-filtering=yes
/interface vlan
add comment=Work interface=bridge name=vlan10-work vlan-id=10
add comment=Home interface=bridge name=vlan20-home vlan-id=20
add comment=IoT interface=bridge name=vlan30-iot vlan-id=30
add comment=Guest interface=bridge name=vlan40-guest vlan-id=40
add comment=Infrastructure interface=bridge name=vlan50-infrastructure \
    vlan-id=50
add comment=Lab interface=bridge name=vlan60-lab vlan-id=60
add comment=Compute interface=bridge name=vlan70-compute vlan-id=70
add comment=Management interface=bridge name=vlan99-management vlan-id=99
/interface list
add comment=defconf name=WAN
add comment=defconf name=LAN
add comment="All internal VLAN interfaces" name=VLAN-LAN
add comment="Management VLAN" name=MGMT
add comment="Home and Guest DNS policy" name=DNS-FILTERED
add comment="Standard DNS policy" name=DNS-STANDARD
/ip pool
add name=pool10-work ranges=10.69.10.100-10.69.10.199
add name=pool20-home ranges=10.69.20.100-10.69.20.199
add name=pool30-iot ranges=10.69.30.100-10.69.30.199
add name=pool40-guest ranges=10.69.40.100-10.69.40.199
add name=pool50-infrastructure ranges=10.69.50.100-10.69.50.199
add name=pool70-compute ranges=10.69.70.100-10.69.70.199
add name=pool99-management ranges=10.69.99.100-10.69.99.199
/ip dhcp-server
add address-pool=pool10-work interface=vlan10-work lease-time=1d name=\
    dhcp10-work
add address-pool=pool20-home interface=vlan20-home lease-time=1d name=\
    dhcp20-home
add address-pool=pool30-iot interface=vlan30-iot lease-time=1d name=\
    dhcp30-iot
add address-pool=pool40-guest interface=vlan40-guest lease-time=1h name=\
    dhcp40-guest
add address-pool=pool50-infrastructure interface=vlan50-infrastructure \
    lease-time=1d name=dhcp50-infrastructure
add address-pool=pool70-compute interface=vlan70-compute lease-time=1d name=\
    dhcp70-compute
add address-pool=pool99-management interface=vlan99-management lease-time=1d \
    name=dhcp99-management
/system script
add dont-require-permissions=no name=wan-upstream-sync owner=netadmin policy=\
    read,write,test source="\
    \n    :local listName \"UPSTREAM-NETWORKS\"\
    \n    :local tag \"AUTO: WAN DHCP network (ether1)\"\
    \n    :local client [/ip dhcp-client find where interface=ether1]\
    \n\
    \n    :if ([:len \$client] != 1) do={\
    \n        :log error \"WAN isolation: expected one DHCP client on ether1\"\
    \n        :error \"Unexpected DHCP client configuration\"\
    \n    }\
    \n\
    \n    :local managed [/ip firewall address-list find where list=\$listName\
    \_and comment=\$tag]\
    \n\
    \n    :if ([/ip dhcp-client get \$client status] = \"bound\") do={\
    \n        :local cidr [/ip dhcp-client get \$client address]\
    \n\
    \n        :if ([:len \$cidr] = 0) do={\
    \n            :log error \"WAN isolation: empty DHCP address\"\
    \n            :error \"Empty DHCP address\"\
    \n        }\
    \n\
    \n        :local current [/ip address find where interface=ether1 and addr\
    ess=\$cidr and dynamic=yes]\
    \n\
    \n        :if ([:len \$current] != 1) do={\
    \n            :log error \"WAN isolation: DHCP address not found on ether1\
    \"\
    \n            :error \"Unexpected WAN address state\"\
    \n        }\
    \n\
    \n        :local network [/ip address get \$current network]\
    \n        :local prefix [:pick \$cidr [:find \$cidr \"/\"] [:len \$cidr]]\
    \n        :local subnet (\$network . \$prefix)\
    \n\
    \n        :local matching [/ip firewall address-list find where list=\$lis\
    tName and comment=\$tag and address=\$subnet]\
    \n\
    \n        :if ([:len \$matching] = 0) do={\
    \n            /ip firewall address-list add list=\$listName address=\$subn\
    et comment=\$tag\
    \n            :log info (\"WAN isolation: added \" . \$subnet)\
    \n        }\
    \n\
    \n        :foreach entry in=\$managed do={\
    \n            :if ([/ip firewall address-list get \$entry address] != \$su\
    bnet) do={\
    \n                /ip firewall address-list remove \$entry\
    \n                :log info \"WAN isolation: removed obsolete subnet\"\
    \n            }\
    \n        }\
    \n    } else={\
    \n        :log warning \"WAN isolation: DHCP not bound; retaining last kno\
    wn subnet\"\
    \n    }\
    \n"
/disk settings
set auto-media-interface=bridge
/interface bridge port
add bridge=bridge comment=defconf frame-types=admit-only-vlan-tagged \
    interface=ether2
add bridge=bridge comment=defconf frame-types=admit-only-vlan-tagged \
    interface=ether3
add bridge=bridge comment=defconf frame-types=\
    admit-only-untagged-and-priority-tagged interface=ether4 pvid=50
add bridge=bridge comment=defconf frame-types=\
    admit-only-untagged-and-priority-tagged interface=ether5 pvid=70
/ip neighbor discovery-settings
set discover-interface-list=MGMT
/ipv6 settings
set accept-redirects=no accept-router-advertisements=no forward=no
/interface bridge vlan
add bridge=bridge comment=Management tagged=bridge,ether2,ether3 vlan-ids=99
add bridge=bridge comment=Work tagged=bridge,ether2 vlan-ids=10
add bridge=bridge comment=Home tagged=bridge,ether2 vlan-ids=20
add bridge=bridge comment=IoT tagged=bridge,ether2 vlan-ids=30
add bridge=bridge comment=Guest tagged=bridge,ether2 vlan-ids=40
add bridge=bridge comment=Infrastructure tagged=bridge untagged=ether4 \
    vlan-ids=50
add bridge=bridge comment=Lab tagged=bridge,ether3 vlan-ids=60
add bridge=bridge comment=Compute tagged=bridge untagged=ether5 vlan-ids=70
/interface list member
add comment=defconf interface=ether1 list=WAN
add interface=vlan10-work list=VLAN-LAN
add interface=vlan20-home list=VLAN-LAN
add interface=vlan30-iot list=VLAN-LAN
add interface=vlan40-guest list=VLAN-LAN
add interface=vlan50-infrastructure list=VLAN-LAN
add interface=vlan60-lab list=VLAN-LAN
add interface=vlan70-compute list=VLAN-LAN
add interface=vlan99-management list=VLAN-LAN
add interface=vlan99-management list=MGMT
add interface=vlan20-home list=DNS-FILTERED
add interface=vlan40-guest list=DNS-FILTERED
add interface=vlan10-work list=DNS-STANDARD
add interface=vlan30-iot list=DNS-STANDARD
add interface=vlan50-infrastructure list=DNS-STANDARD
add interface=vlan60-lab list=DNS-STANDARD
add interface=vlan70-compute list=DNS-STANDARD
add interface=vlan99-management list=DNS-STANDARD
/ip address
add address=10.69.99.1/24 comment="Management gateway" interface=\
    vlan99-management network=10.69.99.0
add address=10.69.10.1/24 comment="Work gateway" interface=vlan10-work \
    network=10.69.10.0
add address=10.69.20.1/24 comment="Home gateway" interface=vlan20-home \
    network=10.69.20.0
add address=10.69.30.1/24 comment="IoT gateway" interface=vlan30-iot network=\
    10.69.30.0
add address=10.69.40.1/24 comment="Guest gateway" interface=vlan40-guest \
    network=10.69.40.0
add address=10.69.50.1/24 comment="Infrastructure gateway" interface=\
    vlan50-infrastructure network=10.69.50.0
add address=10.69.60.1/24 comment="Lab gateway" interface=vlan60-lab network=\
    10.69.60.0
add address=10.69.70.1/24 comment="Compute gateway" interface=vlan70-compute \
    network=10.69.70.0
/ip dhcp-client
add comment=defconf interface=ether1 name=client1 script=\
    "/system script run wan-upstream-sync"
/ip dhcp-server network
add address=10.69.10.0/24 dns-server=10.69.10.1 gateway=10.69.10.1
add address=10.69.20.0/24 dns-server=10.69.20.1 gateway=10.69.20.1
add address=10.69.30.0/24 dns-server=10.69.30.1 gateway=10.69.30.1
add address=10.69.40.0/24 dns-server=10.69.40.1 gateway=10.69.40.1
add address=10.69.50.0/24 dns-server=10.69.50.1 gateway=10.69.50.1
add address=10.69.70.0/24 dns-server=10.69.70.1 gateway=10.69.70.1
add address=10.69.99.0/24 dns-server=10.69.99.1 gateway=10.69.99.1
/ip dns
set allow-remote-requests=yes servers=10.69.50.11
/ip dns static
add address=192.168.88.1 comment=defconf name=router.lan type=A
/ip firewall address-list
add address=10.69.0.0/16 comment="Wroclaw site network" list=SITE-NETWORK
add address=10.69.10.0/24 list=NET-WORK
add address=10.69.20.0/24 list=NET-HOME
add address=10.69.30.0/24 list=NET-IOT
add address=10.69.40.0/24 list=NET-GUEST
add address=10.69.50.0/24 list=NET-INFRASTRUCTURE
add address=10.69.60.0/24 list=NET-LAB
add address=10.69.70.0/24 list=NET-COMPUTE
add address=10.69.99.0/24 list=NET-MANAGEMENT
add address=192.168.31.0/24 comment="Temporary Xiaomi upstream network" list=\
    UPSTREAM-NETWORKS
add address=10.69.50.11 comment="Infrastructure server" list=INFRA-NODE
add address=10.69.70.11 comment="Compute server" list=COMPUTE-NODE
add address=192.168.254.0/24 comment="ZTE upstream management network" list=\
    UPSTREAM-NETWORKS
add address=10.214.0.160/28 comment="AUTO: WAN DHCP network (ether1)" list=\
    UPSTREAM-NETWORKS
/ip firewall filter
add action=jump chain=forward comment="Dispatch: VLAN forward ingress" \
    in-interface-list=VLAN-LAN jump-target=VLAN-FORWARD
add action=jump chain=forward comment="Dispatch: VLAN forward egress" \
    jump-target=VLAN-FORWARD out-interface-list=VLAN-LAN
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
add action=accept chain=VLAN-INPUT comment="INPUT: allow DHCP requests" \
    dst-address=255.255.255.255 dst-port=67 in-interface-list=VLAN-LAN \
    protocol=udp src-address=0.0.0.0 src-port=68
add action=jump chain=VLAN-INPUT comment="INPUT: validate source network" \
    in-interface-list=VLAN-LAN jump-target=VLAN-ANTISPOOF
add action=accept chain=VLAN-INPUT comment=\
    "INPUT: allow established and related" connection-state=\
    established,related
add action=accept chain=VLAN-INPUT comment="INPUT: allow DHCP renewal" \
    dst-port=67 in-interface-list=VLAN-LAN protocol=udp src-port=68
add action=accept chain=VLAN-INPUT comment="INPUT: allow DNS UDP" dst-port=53 \
    in-interface-list=VLAN-LAN protocol=udp
add action=accept chain=VLAN-INPUT comment="INPUT: allow DNS TCP" dst-port=53 \
    in-interface-list=VLAN-LAN protocol=tcp
add action=accept chain=VLAN-INPUT comment="INPUT: allow ICMP" \
    in-interface-list=VLAN-LAN protocol=icmp
add action=accept chain=VLAN-INPUT comment=\
    "INPUT: allow management SSH and WinBox" dst-port=22,8291 \
    in-interface-list=MGMT protocol=tcp src-address-list=NET-MANAGEMENT
add action=accept chain=VLAN-INPUT comment=\
    "INPUT: allow infra recovery access" dst-port=22,8291 in-interface=\
    vlan50-infrastructure protocol=tcp src-address-list=INFRA-NODE
add action=drop chain=VLAN-INPUT comment="INPUT: default deny"
add action=drop chain=VLAN-ANTISPOOF comment="Anti-spoof: Work" in-interface=\
    vlan10-work src-address-list=!NET-WORK
add action=drop chain=VLAN-ANTISPOOF comment="Anti-spoof: Home" in-interface=\
    vlan20-home src-address-list=!NET-HOME
add action=drop chain=VLAN-ANTISPOOF comment="Anti-spoof: IoT" in-interface=\
    vlan30-iot src-address-list=!NET-IOT
add action=drop chain=VLAN-ANTISPOOF comment="Anti-spoof: Guest" \
    in-interface=vlan40-guest src-address-list=!NET-GUEST
add action=drop chain=VLAN-ANTISPOOF comment="Anti-spoof: Infrastructure" \
    in-interface=vlan50-infrastructure src-address-list=!NET-INFRASTRUCTURE
add action=drop chain=VLAN-ANTISPOOF comment="Anti-spoof: Lab" in-interface=\
    vlan60-lab src-address-list=!NET-LAB
add action=drop chain=VLAN-ANTISPOOF comment="Anti-spoof: Compute" \
    in-interface=vlan70-compute src-address-list=!NET-COMPUTE
add action=drop chain=VLAN-ANTISPOOF comment="Anti-spoof: Management" \
    in-interface=vlan99-management src-address-list=!NET-MANAGEMENT
add action=return chain=VLAN-ANTISPOOF comment="Anti-spoof: return to caller"
add action=drop chain=VLAN-FORWARD comment="FORWARD: drop invalid" \
    connection-state=invalid
add action=jump chain=VLAN-FORWARD comment="FORWARD: validate source network" \
    in-interface-list=VLAN-LAN jump-target=VLAN-ANTISPOOF
add action=accept chain=VLAN-FORWARD comment="Management: ZTE Web UI" \
    dst-address=192.168.254.1 dst-port=80,443 in-interface=vlan99-management \
    out-interface-list=WAN protocol=tcp src-address=10.69.99.0/24
add action=drop chain=VLAN-FORWARD comment=\
    "FORWARD: isolate upstream networks" dst-address-list=UPSTREAM-NETWORKS \
    in-interface-list=VLAN-LAN out-interface-list=WAN
add action=accept chain=VLAN-FORWARD comment=\
    "FORWARD: allow established and related" connection-state=\
    established,related
add action=accept chain=VLAN-FORWARD comment="Internet: Work" in-interface=\
    vlan10-work out-interface-list=WAN
add action=accept chain=VLAN-FORWARD comment="Internet: Home" in-interface=\
    vlan20-home out-interface-list=WAN
add action=accept chain=VLAN-FORWARD comment="Internet: Guest" in-interface=\
    vlan40-guest out-interface-list=WAN
add action=accept chain=VLAN-FORWARD comment="Internet: Lab" in-interface=\
    vlan60-lab out-interface-list=WAN
add action=accept chain=VLAN-FORWARD comment="Internet: IoT NTP" dst-port=123 \
    in-interface=vlan30-iot out-interface-list=WAN protocol=udp
add action=accept chain=VLAN-FORWARD comment=\
    "Internet: Infrastructure HTTP HTTPS" dst-port=80,443 in-interface=\
    vlan50-infrastructure out-interface-list=WAN protocol=tcp
add action=accept chain=VLAN-FORWARD comment="Internet: Infrastructure NTP" \
    dst-port=123 in-interface=vlan50-infrastructure out-interface-list=WAN \
    protocol=udp
add action=accept chain=VLAN-FORWARD comment="Internet: Infrastructure ICMP" \
    in-interface=vlan50-infrastructure out-interface-list=WAN protocol=icmp
add action=accept chain=VLAN-FORWARD comment="Internet: Compute HTTP HTTPS" \
    dst-port=80,443 in-interface=vlan70-compute out-interface-list=WAN \
    protocol=tcp
add action=accept chain=VLAN-FORWARD comment="Internet: Compute NTP" \
    dst-port=123 in-interface=vlan70-compute out-interface-list=WAN protocol=\
    udp
add action=accept chain=VLAN-FORWARD comment="Internet: Compute ICMP" \
    in-interface=vlan70-compute out-interface-list=WAN protocol=icmp
add action=accept chain=VLAN-FORWARD comment=\
    "Internet: Management HTTP HTTPS" dst-port=80,443 in-interface=\
    vlan99-management out-interface-list=WAN protocol=tcp
add action=accept chain=VLAN-FORWARD comment="Internet: Management NTP" \
    dst-port=123 in-interface=vlan99-management out-interface-list=WAN \
    protocol=udp
add action=accept chain=VLAN-FORWARD comment="Internet: Management ICMP" \
    in-interface=vlan99-management out-interface-list=WAN protocol=icmp
add action=accept chain=VLAN-FORWARD comment="Management: SSH to infra" \
    dst-address-list=INFRA-NODE dst-port=22 in-interface=vlan99-management \
    out-interface=vlan50-infrastructure protocol=tcp
add action=accept chain=VLAN-FORWARD comment="Management: ICMP to infra" \
    dst-address-list=INFRA-NODE in-interface=vlan99-management out-interface=\
    vlan50-infrastructure protocol=icmp
add action=drop chain=VLAN-FORWARD comment="FORWARD: default deny"
add action=drop chain=input comment="INPUT: drop invalid" connection-state=\
    invalid
add action=accept chain=input comment="INPUT: allow established and related" \
    connection-state=established,related
add action=accept chain=input comment="INPUT: allow WAN DHCP client" \
    dst-port=68 in-interface-list=WAN protocol=udp src-port=67
add action=accept chain=input comment="INPUT: allow ICMP" protocol=icmp
add action=drop chain=input comment="INPUT: default deny non-VLAN"
add action=drop chain=forward comment="FORWARD: default deny non-VLAN"
/ip firewall nat
add action=masquerade chain=srcnat comment="defconf: masquerade" \
    ipsec-policy=out,none out-interface-list=WAN
/ip service
set ftp disabled=yes
set ssh available-from=10.69.99.0/24,10.69.50.11/32
set telnet disabled=yes
set www disabled=yes
set reverse-proxy disabled=yes
set winbox available-from=10.69.99.0/24,10.69.50.11/32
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
set name=hex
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
