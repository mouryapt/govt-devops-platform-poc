# linux_baseline::hardening — OS hardening enforcement
class linux_baseline::hardening {
  # Disable unused filesystems
  $blacklisted_modules = ['cramfs', 'freevxfs', 'jffs2', 'hfs', 'hfsplus', 'squashfs', 'udf']
  $blacklisted_modules.each |String $mod| {
    file { "/etc/modprobe.d/blacklist-${mod}.conf":
      ensure  => present,
      content => "install ${mod} /bin/true\n",
      mode    => '0644',
      owner   => 'root',
      group   => 'root',
    }
  }

  # Kernel sysctl hardening
  file { '/etc/sysctl.d/99-puppet-hardening.conf':
    ensure  => present,
    content => @("SYSCTL"),
      # Puppet-managed kernel hardening
      net.ipv4.ip_forward = 0
      net.ipv4.conf.all.send_redirects = 0
      net.ipv4.conf.all.accept_redirects = 0
      net.ipv4.conf.all.log_martians = 1
      net.ipv4.icmp_echo_ignore_broadcasts = 1
      net.ipv4.tcp_syncookies = 1
      kernel.randomize_va_space = 2
      fs.suid_dumpable = 0
      | SYSCTL
    mode    => '0644',
    owner   => 'root',
    group   => 'root',
    notify  => Exec['apply_sysctl'],
  }

  exec { 'apply_sysctl':
    command     => '/sbin/sysctl --system',
    refreshonly => true,
    path        => ['/sbin', '/usr/sbin'],
  }

  # Ensure auditd is running
  service { 'auditd':
    ensure => running,
    enable => true,
  }

  # Ensure fail2ban is running
  service { 'fail2ban':
    ensure => running,
    enable => true,
  }

  # Restrict su to wheel group
  file { '/etc/pam.d/su':
    ensure  => present,
    content => "auth required pam_wheel.so use_uid group=wheel\n",
    mode    => '0640',
    owner   => 'root',
    group   => 'root',
  }
}
