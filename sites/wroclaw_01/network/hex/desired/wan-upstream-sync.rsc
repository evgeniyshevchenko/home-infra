:local listName "UPSTREAM-NETWORKS"
:local tag "AUTO: WAN DHCP network (ether1)"
:local client [/ip dhcp-client find where interface=ether1]

:if ([:len $client] != 1) do={
    :log error "WAN isolation: expected one DHCP client on ether1"
    :error "Unexpected DHCP client configuration"
}

:local managed [/ip firewall address-list find where list=$listName and comment=$tag]

:if ([/ip dhcp-client get $client status] = "bound") do={
    :local cidr [/ip dhcp-client get $client address]

    :if ([:len $cidr] = 0) do={
        :log error "WAN isolation: empty DHCP address"
        :error "Empty DHCP address"
    }

    :local current [/ip address find where interface=ether1 and address=$cidr and dynamic=yes]

    :if ([:len $current] != 1) do={
        :log error "WAN isolation: DHCP address not found on ether1"
        :error "Unexpected WAN address state"
    }

    :local network [/ip address get $current network]
    :local prefix [:pick $cidr [:find $cidr "/"] [:len $cidr]]
    :local subnet ($network . $prefix)

    :local matching [/ip firewall address-list find where list=$listName and comment=$tag and address=$subnet]

    :if ([:len $matching] = 0) do={
        /ip firewall address-list add list=$listName address=$subnet comment=$tag
        :log info ("WAN isolation: added " . $subnet)
    }

    :foreach entry in=$managed do={
        :if ([/ip firewall address-list get $entry address] != $subnet) do={
            /ip firewall address-list remove $entry
            :log info "WAN isolation: removed obsolete subnet"
        }
    }
} else={
    :log warning "WAN isolation: DHCP not bound; retaining last known subnet"
}
