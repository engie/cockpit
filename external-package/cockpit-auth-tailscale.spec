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

# Subpackage for the optional proxy
%package proxy
Summary:        Reverse proxy for Cockpit Tailscale SSO (no core patches needed)
BuildArch:      %{_arch}
BuildRequires:  golang >= 1.18
Requires:       %{name} = %{version}-%{release}

%description
Enables Cockpit to authenticate users via Tailscale SSO when running
behind Tailscale Serve proxy. Tailscale Serve adds identity headers
that this package uses for passwordless authentication.

This base package contains the authentication command and configuration.
For a solution that requires no cockpit-ws modifications, install the
cockpit-auth-tailscale-proxy subpackage.

%description proxy
A small reverse proxy that converts Tailscale-User-Login headers to
Authorization headers, enabling Tailscale SSO without patching cockpit-ws.

Install this if you want Tailscale SSO without modifying cockpit-ws core.

%prep
%setup -q

%build
# Build the Go proxy for the proxy subpackage
%if 0%{?with_proxy}
go build -o tailscale-cockpit-proxy tailscale-cockpit-proxy.go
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

%post
echo "cockpit-auth-tailscale installed."
echo ""
echo "Configuration options:"
echo "  1. Use cockpit-auth-tailscale-proxy (no core changes)"
echo "     dnf install cockpit-auth-tailscale-proxy"
echo "  2. Patch cockpit-ws (see docs)"
echo "  3. Use nginx/HAProxy (see docs)"
echo ""
echo "See %{_docdir}/%{name}/SETUP.md for complete instructions."
echo ""
echo "SECURITY WARNING:"
echo "Only enable this when Cockpit is exclusively accessible through"
echo "Tailscale Serve. Configure your firewall to block direct access."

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

%changelog
* Sun Jan 12 2025 Your Name <you@example.com> - 1.0.0-1
- Initial release
- Tailscale SSO authentication support
- User mapping via environment variables
- Optional proxy subpackage for zero-modification deployment
