# linux_baseline — Main manifest
# Enforces government-grade Linux baseline: packages, hardening, firewall, drift detection
class linux_baseline (
  String  $project           = 'govt-platform',
  String  $environment       = 'production',
  Boolean $enforce_firewall  = true,
  Boolean $enforce_hardening = true,
  Array   $allowed_ssh_users = [],
) {
  include linux_baseline::packages
  include linux_baseline::hardening
  if $enforce_firewall {
    include linux_baseline::firewall
  }

  # Audit log for Puppet runs — government compliance trail
  file { '/var/log/puppet_compliance.log':
    ensure => present,
    mode   => '0640',
    owner  => 'root',
    group  => 'adm',
  }

  exec { 'record_puppet_run':
    command => "/bin/echo \"$(date -u +%Y-%m-%dT%H:%M:%SZ) PUPPET_RUN project=${project} env=${environment} node=$(hostname)\" >> /var/log/puppet_compliance.log",
    path    => ['/bin', '/usr/bin'],
    require => File['/var/log/puppet_compliance.log'],
  }
}
