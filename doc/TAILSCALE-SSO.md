# Tailscale SSO Configuration for Cockpit

This document describes how to configure Cockpit to use Tailscale Single Sign-On (SSO) authentication when running behind a [Tailscale Serve](https://tailscale.com/kb/1312/serve) proxy.

## Overview

When Cockpit is accessed through Tailscale Serve, Tailscale automatically adds identity headers to all requests:
- `Tailscale-User-Login`: The user's login email (e.g., `alice@example.com`)
- `Tailscale-User-Name`: The user's display name
- `Tailscale-User-Profile-Pic`: The user's profile picture URL

Cockpit can use these headers to automatically authenticate users without requiring a separate password login.

## Prerequisites

1. A working Tailscale setup with a tailnet
2. Cockpit installed and running
3. Tailscale Serve configured to proxy to Cockpit

## Security Requirements

**IMPORTANT**: Only enable Tailscale SSO when:
- Cockpit is **exclusively** accessible through Tailscale Serve
- Cockpit listens **only on localhost** (127.0.0.1)
- Direct access to Cockpit is blocked by firewall rules

If Cockpit is accessible directly without going through Tailscale Serve, an attacker could spoof the Tailscale headers and gain unauthorized access.

## Setup Instructions

### 1. Configure Tailscale Serve

Set up Tailscale Serve to proxy to your Cockpit instance:

```bash
# Proxy HTTPS traffic on port 443 to Cockpit on localhost:9090
tailscale serve https / http://127.0.0.1:9090
```

### 2. Configure Cockpit

Create or edit `/etc/cockpit/cockpit.conf`:

```ini
[WebService]
# Make sure Cockpit only listens on localhost
# This is usually configured in the systemd socket unit

[tailscale-sso]
command = /usr/libexec/cockpit-auth-tailscale
timeout = 30
```

### 3. Configure User Mapping

The Tailscale user email needs to be mapped to a local system user. There are several ways to do this:

#### Option 1: Automatic mapping (simplest)

By default, the auth command extracts the username from the email (the part before `@`) and uses that as the local username.

For example:
- `alice@example.com` → `alice`
- `bob@example.com` → `bob`

This works if your Tailscale user emails match your local usernames.

#### Option 2: Environment variable mapping (specific users)

For specific user mappings, set environment variables in the cockpit-ws service:

Edit `/etc/systemd/system/cockpit.service.d/tailscale.conf`:

```ini
[Service]
Environment="COCKPIT_TAILSCALE_USER_MAP_ALICE_AT_EXAMPLE_COM=admin"
Environment="COCKPIT_TAILSCALE_USER_MAP_BOB_AT_EXAMPLE_COM=bob"
```

Note: The email is normalized to uppercase with special characters replaced:
- `@` becomes `_AT_`
- `.` becomes `_`
- `-` becomes `_`

Then reload systemd and restart cockpit-ws:

```bash
systemctl daemon-reload
systemctl restart cockpit.socket
```

#### Option 3: JSON mapping (multiple users)

For mapping multiple users, use a JSON configuration:

Edit `/etc/systemd/system/cockpit.service.d/tailscale.conf`:

```ini
[Service]
Environment='COCKPIT_TAILSCALE_USER_MAP={"alice@example.com":"admin","bob@example.com":"bob","charlie@company.org":"charlie"}'
```

Then reload and restart:

```bash
systemctl daemon-reload
systemctl restart cockpit.socket
```

### 4. Disable Other Authentication Methods (Optional)

If you want to use **only** Tailscale SSO and disable password authentication:

Edit `/etc/cockpit/cockpit.conf`:

```ini
[basic]
action = none

[negotiate]
action = none

[tailscale-sso]
command = /usr/libexec/cockpit-auth-tailscale
timeout = 30
```

### 5. Test the Configuration

1. Access Cockpit through your Tailscale URL (e.g., `https://yourhost.tailnet-name.ts.net/`)
2. You should be automatically logged in as the mapped user
3. Check the logs for any errors:

```bash
journalctl -u cockpit-ws -f
```

## Troubleshooting

### Authentication fails

Check the cockpit-ws logs:

```bash
journalctl -u cockpit-ws -n 100
```

Look for messages from `cockpit-auth-tailscale` that indicate:
- Whether the Tailscale header was received
- What Tailscale user was detected
- What local user it was mapped to
- Any errors in the mapping process

### User mapping not working

Test the mapping manually:

```bash
# Set up environment variables
export COCKPIT_TAILSCALE_USER_MAP='{"alice@example.com":"admin"}'

# Run the auth command directly
echo '16\n\n{"command":"authorize","challenge":"*","cookie":"test"}' | \
  /usr/libexec/cockpit-auth-tailscale localhost
```

### Headers not being received

Verify that:
1. You're accessing Cockpit through the Tailscale Serve proxy
2. Tailscale Serve is properly configured
3. The request is coming from within your tailnet (not from Funnel)

Check Tailscale Serve status:

```bash
tailscale serve status
```

## Example Complete Setup

Here's a complete working example:

### 1. Tailscale Serve Configuration

```bash
tailscale serve https / http://127.0.0.1:9090
```

### 2. `/etc/cockpit/cockpit.conf`

```ini
[WebService]
LoginTitle = My Organization - Cockpit

[tailscale-sso]
command = /usr/libexec/cockpit-auth-tailscale
timeout = 30

# Disable password authentication
[basic]
action = none

[negotiate]
action = none
```

### 3. `/etc/systemd/system/cockpit.service.d/tailscale.conf`

```ini
[Service]
Environment='COCKPIT_TAILSCALE_USER_MAP={"alice@example.com":"admin","bob@example.com":"bob"}'
```

### 4. Firewall Rules

Ensure Cockpit is only accessible locally:

```bash
# Block external access to port 9090
firewall-cmd --permanent --remove-service=cockpit
firewall-cmd --reload
```

### 5. Restart Services

```bash
systemctl daemon-reload
systemctl restart cockpit.socket
```

Now users in your tailnet can access Cockpit at `https://yourhost.tailnet.ts.net/` and will be automatically logged in!

## Security Best Practices

1. **Never expose Cockpit directly**: Always ensure Cockpit is only accessible through Tailscale Serve
2. **Use ACLs**: Configure Tailscale ACLs to restrict which users can access the Cockpit service
3. **Regular audits**: Regularly review who has access to your tailnet and Cockpit
4. **Least privilege**: Map Tailscale users to local accounts with appropriate permissions
5. **Monitor logs**: Regularly check cockpit-ws logs for suspicious activity

## References

- [Tailscale Serve Documentation](https://tailscale.com/kb/1312/serve)
- [Cockpit Authentication Documentation](./authentication.md)
- [Cockpit Configuration Documentation](./man/pages/cockpit.conf.5.adoc)
