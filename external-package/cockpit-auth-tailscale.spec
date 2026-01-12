Name:           cockpit-auth-tailscale
Version:        1.0.0
Release:        1%{?dist}
Summary:        Tailscale SSO authentication for Cockpit

License:        LGPLv2+
URL:            https://github.com/cockpit-project/cockpit-auth-tailscale
Source0:        %{name}-%{version}.tar.gz

BuildArch:      noarch
Requires:       cockpit-ws >= 200
Requires:       python3

# Subpackage for the optional simple proxy (Tailscale Serve method)
%package proxy
Summary:        Reverse proxy for Cockpit Tailscale SSO (no core patches needed)
BuildArch:      %{_arch}
BuildRequires:  golang >= 1.18
Requires:       %{name} = %{version}-%{release}

# Subpackage for tsnet-based proxy (RECOMMENDED)
%package tsnet
Summary:        Tailscale tsnet proxy for Cockpit SSO (recommended, most secure)
BuildArch:      %{_arch}
BuildRequires:  golang >= 1.19
Requires:       %{name} = %{version}-%{release}
Conflicts:      %{name}-proxy

%description
Enables Cockpit to authenticate users via Tailscale SSO when running
behind Tailscale Serve proxy. Tailscale Serve adds identity headers
that this package uses for passwordless authentication.

This base package contains the authentication command and configuration.

For a solution that requires no cockpit-ws modifications, install either:
  - cockpit-auth-tailscale-tsnet (RECOMMENDED - most secure)
  - cockpit-auth-tailscale-proxy (simple reverse proxy)

%description proxy
A small reverse proxy that converts Tailscale-User-Login headers to
Authorization headers, enabling Tailscale SSO without patching cockpit-ws.

Requires Tailscale Serve to be configured separately.

Install this if you want a simple reverse proxy approach.

%description tsnet
A Tailscale-native proxy that joins your tailnet as a node and provides
Cockpit SSO with cryptographically verified user identities.

RECOMMENDED: This is the most secure and easiest to configure option.
No Tailscale Serve configuration needed - just start the service.

Features:
- Proxy becomes a Tailscale node on your tailnet
- Direct integration with Tailscale WhoIs API
- Cryptographically verified user identities
- Simpler setup (no Tailscale Serve config required)
- More secure (no header trust required)

%prep
%setup -q

%build
# Build the simple Go proxy for the proxy subpackage
%if 0%{?with_proxy}
go build -o tailscale-cockpit-proxy tailscale-cockpit-proxy.go
%endif

# Build the tsnet proxy for the tsnet subpackage
%if 0%{?with_tsnet}
go build -o cockpit-tsnet-proxy cockpit-tsnet-proxy.go
%endif

%install
# Install auth command
install -D -m 755 cockpit-auth-tailscale %{buildroot}%{_libexecdir}/cockpit-auth-tailscale

# Install configuration
install -D -m 644 conf.d/50-tailscale-sso.conf %{buildroot}%{_sysconfdir}/cockpit/conf.d/50-tailscale-sso.conf

# Install documentation
install -D -m 644 README.md %{buildroot}%{_docdir}/%{name}/README.md
install -D -m 644 SETUP.md %{buildroot}%{_docdir}/%{name}/SETUP.md

# Install patch as documentation (for users who want to patch cockpit-ws)
install -D -m 644 patches/001-tailscale-header-support.patch %{buildroot}%{_docdir}/%{name}/patches/001-tailscale-header-support.patch

# Install proxy subpackage files
%if 0%{?with_proxy}
install -D -m 755 tailscale-cockpit-proxy %{buildroot}%{_libexecdir}/tailscale-cockpit-proxy
install -D -m 644 systemd/tailscale-cockpit-proxy.service %{buildroot}%{_unitdir}/tailscale-cockpit-proxy.service
%endif

# Install tsnet subpackage files
%if 0%{?with_tsnet}
install -D -m 755 cockpit-tsnet-proxy %{buildroot}%{_libexecdir}/cockpit-tsnet-proxy
install -D -m 644 systemd/cockpit-tsnet-proxy.service %{buildroot}%{_unitdir}/cockpit-tsnet-proxy.service
install -D -m 644 TSNET-APPROACH.md %{buildroot}%{_docdir}/%{name}/TSNET-APPROACH.md
%endif

%files
%{_libexecdir}/cockpit-auth-tailscale
%config(noreplace) %{_sysconfdir}/cockpit/conf.d/50-tailscale-sso.conf
%doc %{_docdir}/%{name}/README.md
%doc %{_docdir}/%{name}/SETUP.md
%doc %{_docdir}/%{name}/patches/001-tailscale-header-support.patch
%license LICENSE

%if 0%{?with_proxy}
%files proxy
%{_libexecdir}/tailscale-cockpit-proxy
%{_unitdir}/tailscale-cockpit-proxy.service
%endif

%if 0%{?with_tsnet}
%files tsnet
%{_libexecdir}/cockpit-tsnet-proxy
%{_unitdir}/cockpit-tsnet-proxy.service
%doc %{_docdir}/%{name}/TSNET-APPROACH.md
%endif

%post
echo "cockpit-auth-tailscale installed."
echo ""
echo "Configuration options (choose one):"
echo "  1. tsnet proxy (RECOMMENDED - most secure, easiest)"
echo "     dnf install cockpit-auth-tailscale-tsnet"
echo "  2. Simple proxy with Tailscale Serve"
echo "     dnf install cockpit-auth-tailscale-proxy"
echo "  3. Patch cockpit-ws (see docs)"
echo "  4. Use nginx/HAProxy (see docs)"
echo ""
echo "See %{_docdir}/%{name}/SETUP.md for complete instructions."
echo ""
echo "SECURITY WARNING:"
echo "Only enable this when Cockpit is exclusively accessible through"
echo "Tailscale. Configure your firewall to block direct access."

%if 0%{?with_proxy}
%post proxy
%systemd_post tailscale-cockpit-proxy.service
echo ""
echo "tailscale-cockpit-proxy installed."
echo "Enable with: systemctl enable --now tailscale-cockpit-proxy"
echo "Configure Tailscale Serve: tailscale serve https / http://127.0.0.1:9091"

%preun proxy
%systemd_preun tailscale-cockpit-proxy.service

%postun proxy
%systemd_postun_with_restart tailscale-cockpit-proxy.service
%endif

%if 0%{?with_tsnet}
%post tsnet
%systemd_post cockpit-tsnet-proxy.service
echo ""
echo "cockpit-tsnet-proxy installed (RECOMMENDED method)."
echo ""
echo "Setup:"
echo "  1. Start service: systemctl enable --now cockpit-tsnet-proxy"
echo "  2. Authorize the node (check logs for auth URL)"
echo "  3. Access at: https://cockpit.your-tailnet.ts.net"
echo ""
echo "No Tailscale Serve configuration needed!"
echo ""
echo "See %{_docdir}/%{name}/TSNET-APPROACH.md for details."

%preun tsnet
%systemd_preun cockpit-tsnet-proxy.service

%postun tsnet
%systemd_postun_with_restart cockpit-tsnet-proxy.service
%endif

%changelog
* Sun Jan 12 2025 Your Name <you@example.com> - 1.0.0-1
- Initial release
- Tailscale SSO authentication support
- User mapping via environment variables
- Optional proxy subpackage for zero-modification deployment
