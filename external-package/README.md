# cockpit-auth-tailscale

Tailscale SSO authentication for Cockpit - standalone package

## Overview

This package enables Cockpit to authenticate users via Tailscale SSO without requiring changes to cockpit-ws core.

## Quick Start (Recommended: tsnet)

**Easiest and most secure method:**

```bash
# Install
dnf install cockpit-auth-tailscale-tsnet

# Start the service
systemctl enable --now cockpit-tsnet-proxy

# Authorize the node (check logs for auth URL)
journalctl -u cockpit-tsnet-proxy -f

# Access Cockpit at: https://cockpit.your-tailnet.ts.net
```

**Done!** No additional configuration needed.

## Architecture Options

### Option 1: tsnet Proxy (✨ RECOMMENDED)

```
User → tsnet Proxy (Tailscale node) → cockpit-ws
```

- ✅ Easiest setup - just one service
- ✅ Most secure - cryptographically verified identities
- ✅ No Tailscale Serve config needed
- ✅ Proxy becomes a Tailscale node

### Option 2: Simple Proxy with Tailscale Serve

```
User → Tailscale Serve → Simple Proxy → cockpit-ws
```

- Uses Tailscale Serve to add headers
- Simple reverse proxy converts headers
- Requires Tailscale Serve configuration

## Package Contents

```
/usr/libexec/cockpit-auth-tailscale       - Authentication command
/etc/cockpit/conf.d/50-tailscale-sso.conf - Default configuration
/etc/nginx/conf.d/cockpit-tailscale.conf  - Nginx proxy configuration (optional)
/usr/share/doc/cockpit-auth-tailscale/    - Documentation
```

## Installation

### From RPM

```bash
dnf install cockpit-auth-tailscale
```

### Manual Installation

```bash
# Install the auth command
install -m 755 cockpit-auth-tailscale /usr/libexec/

# Configure Cockpit
cat > /etc/cockpit/conf.d/50-tailscale-sso.conf <<EOF
[tailscale-sso]
command = /usr/libexec/cockpit-auth-tailscale
timeout = 30
EOF

# Configure nginx proxy (if using nginx method)
install -m 644 nginx/cockpit-tailscale.conf /etc/nginx/conf.d/
systemctl restart nginx
```

## Configuration Methods

### Method 1: Using nginx Proxy (Recommended for external package)

This method requires no changes to cockpit-ws.

**nginx configuration** (`/etc/nginx/conf.d/cockpit-tailscale.conf`):

```nginx
# Nginx listens on :9091 and proxies to cockpit-ws on :9090
# Tailscale Serve proxies to nginx on :9091

server {
    listen 127.0.0.1:9091;
    server_name _;

    # Convert Tailscale header to Authorization header
    location / {
        # Check if Tailscale-User-Login header exists
        set $tailscale_user $http_tailscale_user_login;
        set $auth_header "";

        # If Tailscale user exists, create Authorization header
        if ($tailscale_user) {
            # Base64 encode the email
            # Note: nginx doesn't have built-in base64, so we use a workaround
            set $auth_header "Tailscale-SSO $tailscale_user";
        }

        proxy_pass http://127.0.0.1:9090;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # Pass the authorization header
        proxy_set_header Authorization $auth_header;

        # WebSocket support
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
    }
}
```

**Tailscale configuration**:
```bash
# Point Tailscale Serve to nginx instead of directly to cockpit
tailscale serve https / http://127.0.0.1:9091
```

### Method 2: Using cockpit-ws Patch (Cleaner but requires core change)

If you can patch cockpit-ws, include the patch in your package:

**Package includes**:
- `cockpit-auth-tailscale` - auth command
- `patches/001-tailscale-header-support.patch` - Small patch for cockpitauth.c
- RPM spec applies patch during build

### Method 3: Using a Custom Wrapper Service

Create a small Python/Go service that wraps the Cockpit protocol and injects the header transformation.

## User Mapping Configuration

Create systemd override for cockpit-ws:

```bash
mkdir -p /etc/systemd/system/cockpit.service.d/
cat > /etc/systemd/system/cockpit.service.d/tailscale-users.conf <<EOF
[Service]
Environment='COCKPIT_TAILSCALE_USER_MAP={"alice@example.com":"admin","bob@example.com":"bob"}'
EOF

systemctl daemon-reload
systemctl restart cockpit.socket
```

## Security

⚠️ **CRITICAL**: Only use this when:
- Cockpit is accessible ONLY through Tailscale Serve
- Cockpit listens ONLY on 127.0.0.1
- Firewall blocks external access to ports 9090/9091

## Building RPM

See `cockpit-auth-tailscale.spec` for RPM packaging.

## Upstream Integration

The small patch to cockpit-ws could be submitted upstream as a generic feature for custom authentication headers. Once upstreamed, this package would require no core changes.
