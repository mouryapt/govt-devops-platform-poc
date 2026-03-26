# linux_baseline::packages — package baseline enforcement
class linux_baseline::packages {
  $required_packages = [
    'auditd',
    'aide',
    'fail2ban',
    'unattended-upgrades',
    'logrotate',
    'rsyslog',
    'iptables-persistent',
    'ca-certificates',
  ]

  $removed_packages = [
    'telnet',
    'rsh-client',
    'rsh-server',
    'nis',
    'tftp',
    'tftp-server',
    'talk',
    'talk-server',
    'xinetd',
  ]

  package { $required_packages:
    ensure => installed,
  }

  package { $removed_packages:
    ensure => absent,
  }

  # Enable automatic security updates
  file { '/etc/apt/apt.conf.d/20auto-upgrades':
    ensure  => present,
    content => @(UPGRADES),
      APT::Periodic::Update-Package-Lists "1";
      APT::Periodic::Unattended-Upgrade "1";
      APT::Periodic::AutocleanInterval "7";
      | UPGRADES
    mode    => '0644',
    owner   => 'root',
    group   => 'root',
    require => Package['unattended-upgrades'],
  }
}
