# linux_baseline::firewall — iptables firewall policy enforcement
class linux_baseline::firewall (
  Array  $allowed_inbound_ports = [22, 443],
  Array  $allowed_outbound_ports = [80, 443, 53, 123],
  String $management_cidr = '10.0.0.0/8',
) {
  # Ensure iptables-persistent is installed
  package { 'iptables-persistent':
    ensure => installed,
  }

  # Deploy firewall ruleset from file
  file { '/etc/iptables/rules.v4':
    ensure  => present,
    content => template('linux_baseline/iptables.rules.erb'),
    mode    => '0600',
    owner   => 'root',
    group   => 'root',
    notify  => Exec['restore_iptables'],
    require => Package['iptables-persistent'],
  }

  # Apply rules immediately
  exec { 'restore_iptables':
    command     => '/sbin/iptables-restore /etc/iptables/rules.v4',
    refreshonly => true,
    path        => ['/sbin', '/usr/sbin'],
  }

  # Persist across reboots
  exec { 'persist_iptables':
    command => '/usr/sbin/netfilter-persistent save',
    path    => ['/usr/sbin'],
    require => Exec['restore_iptables'],
  }

  # Validate firewall is active
  exec { 'validate_iptables':
    command => '/sbin/iptables -L INPUT -n | grep -q ACCEPT',
    path    => ['/sbin', '/bin'],
    require => Exec['restore_iptables'],
  }
}
