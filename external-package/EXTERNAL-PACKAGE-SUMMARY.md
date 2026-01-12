# Creating cockpit-auth-tailscale as an External Package

## Summary

Yes! The Tailscale SSO functionality **can be packaged as a separate RPM** outside the core Cockpit repository. This document explains the complete approach.

## Package Structure

```
cockpit-auth-tailscale/
├── cockpit-auth-tailscale          # Auth command (Python)
├── tailscale-cockpit-proxy.go      # Optional proxy (Go)
├── conf.d/
│   └── 50-tailscale-sso.conf       # Cockpit configuration
├── systemd/
│   └── tailscale-cockpit-proxy.service
├── patches/
│   └── 001-tailscale-header-support.patch  # Optional cockpit-ws patch
├── cockpit-auth-tailscale.spec     # RPM spec
├── README.md                       # Overview
└── SETUP.md                        # Setup guide
```

## Three Deployment Options

### Option 1: Standalone with Proxy (✅ Recommended for External Package)

**Architecture:**
```
Tailscale Serve → tailscale-cockpit-proxy (Go) → cockpit-ws
```

**Advantages:**
- ✅ **Zero cockpit-ws modifications**
- ✅ Clean, modular design
- ✅ Easy to package and maintain separately
- ✅ User just installs RPM and enables service

**What's in the package:**
- `cockpit-auth-tailscale` - Python auth command
- `tailscale-cockpit-proxy` - Small Go reverse proxy
- Systemd service for the proxy
- Configuration files

**User installation:**
```bash
dnf install cockpit-auth-tailscale-proxy
systemctl enable --now tailscale-cockpit-proxy
tailscale serve https / http://127.0.0.1:9091
```

**This is the best option for a standalone package.**

---

### Option 2: With Optional Patch

**Architecture:**
```
Tailscale Serve → cockpit-ws (patched)
```

**What's in the package:**
- `cockpit-auth-tailscale` - Python auth command
- `001-tailscale-header-support.patch` - 30-line patch for cockpit-ws
- Configuration files

**User has two choices:**

**A. Use without patching** (with proxy):
```bash
dnf install cockpit-auth-tailscale-proxy
# Use the proxy as in Option 1
```

**B. Apply patch to cockpit-ws** (more integrated):
```bash
dnf install cockpit-auth-tailscale
cd /path/to/cockpit-source
patch -p1 < /usr/share/doc/cockpit-auth-tailscale/patches/001-tailscale-header-support.patch
# Rebuild cockpit
```

**Advantages:**
- ✅ Flexibility - works with or without patching
- ✅ Patch is small and could be upstreamed
- ✅ Clean package even without the patch

---

### Option 3: Using Existing Infrastructure

**For users with nginx/HAProxy:**

The package provides example configurations for nginx and HAProxy. Users can integrate into their existing reverse proxy setup.

---

## What Changed in Core Cockpit?

The core change is **minimal** - only one function in `cockpitauth.c`:

```c
// In cockpit_auth_steal_authorization():
// Check for Tailscale-User-Login header first
gchar *tailscale_user = g_hash_table_lookup (headers, "Tailscale-User-Login");
if (tailscale_user && cockpit_conf_string ("tailscale-sso", "action") != NULL)
  {
    // Create synthetic authorization header
    gchar *encoded = g_base64_encode ((const guchar *)tailscale_user, strlen (tailscale_user));
    line = g_strdup_printf ("Tailscale-SSO %s", encoded);
    g_free (encoded);
  }
```

**This change:**
- Is ~15 lines of code
- Is generic (supports any custom header-based auth)
- Could be upstreamed as a feature
- Is **not required** if using the proxy (Option 1)

---

## Building the External Package

### Prerequisites

```bash
# For the base package
dnf install python3 rpm-build

# For the proxy subpackage
dnf install golang >= 1.18
```

### Build Process

```bash
# 1. Create source tarball
cd external-package/
tar czf cockpit-auth-tailscale-1.0.0.tar.gz \
  cockpit-auth-tailscale \
  tailscale-cockpit-proxy.go \
  conf.d/ \
  systemd/ \
  patches/ \
  README.md \
  SETUP.md \
  LICENSE

# 2. Build RPM
rpmbuild -ba --define "with_proxy 1" cockpit-auth-tailscale.spec

# This creates:
# - cockpit-auth-tailscale-1.0.0-1.noarch.rpm (base package)
# - cockpit-auth-tailscale-proxy-1.0.0-1.x86_64.rpm (proxy subpackage)
```

### Distribution

```bash
# Users can install just the auth command:
dnf install cockpit-auth-tailscale

# Or with the proxy (recommended):
dnf install cockpit-auth-tailscale-proxy
```

---

## Installation and Usage

### For End Users

**Complete installation (proxy method):**

```bash
# 1. Install package
dnf install cockpit-auth-tailscale-proxy

# 2. Configure user mapping
cat > /etc/systemd/system/cockpit.service.d/tailscale-users.conf <<EOF
[Service]
Environment='COCKPIT_TAILSCALE_USER_MAP={"alice@example.com":"admin"}'
EOF

# 3. Enable proxy
systemctl daemon-reload
systemctl enable --now tailscale-cockpit-proxy

# 4. Configure Tailscale Serve
tailscale serve https / http://127.0.0.1:9091

# Done! Access Cockpit through Tailscale URL
```

---

## Advantages of External Package

### For Maintainers

1. **Independent release cycle** - Update without waiting for Cockpit releases
2. **Easier testing** - Test against multiple Cockpit versions
3. **Focused scope** - Only Tailscale SSO, no other concerns
4. **Community contributions** - Easier for community to contribute

### For Users

1. **Easy installation** - Simple `dnf install`
2. **No core modifications** - Cockpit stays pristine (with proxy option)
3. **Clear documentation** - Focused on one feature
4. **Optional integration** - Can patch core if desired

### For Cockpit Project

1. **Reduced core complexity** - Feature is external
2. **Easier maintenance** - No Tailscale-specific code in core
3. **Could upstream later** - Patch is generic and could be integrated

---

## Upstreaming Path

The ~30-line patch could be submitted to Cockpit upstream as:

**"Add support for custom authentication headers"**

This is a generic feature that would benefit other SSO providers too (not just Tailscale). Any reverse proxy could then add custom headers for authentication.

If upstreamed, the external package would require zero modifications to cockpit-ws.

---

## Comparison Table

| Aspect | Core Integration | External Package (with proxy) | External Package (with patch) |
|--------|-----------------|-------------------------------|------------------------------|
| Cockpit modifications | Required | **None** ✅ | Optional |
| Installation | One package | Two packages | One or two packages |
| Performance | Best | Tiny overhead | Best |
| Maintenance | Coupled to Cockpit | Independent | Independent |
| Flexibility | Less | **Most** ✅ | High |
| User experience | Simple | Very simple | Simple |

---

## Recommendation

**For an external package, use Option 1 (proxy-based) as the primary/default installation method:**

1. Build RPM with both base and proxy subpackages
2. Document proxy method as recommended approach
3. Provide patch as alternative for advanced users
4. Consider submitting patch upstream for future integration

This gives users:
- ✅ Zero-modification deployment
- ✅ Clean separation from core
- ✅ Easy to install and maintain
- ✅ Option to integrate deeper if desired

---

## Next Steps

### To Create the External Package:

1. ✅ **Done** - Create package structure (this directory)
2. ✅ **Done** - Write auth command
3. ✅ **Done** - Write proxy
4. ✅ **Done** - Write RPM spec
5. ✅ **Done** - Write documentation
6. **TODO** - Add LICENSE file
7. **TODO** - Test on RHEL/Fedora
8. **TODO** - Create GitHub repository
9. **TODO** - Publish to Copr or similar
10. **TODO** - Consider upstreaming patch

### To Test:

```bash
# Build and install locally
rpmbuild -ba --define "with_proxy 1" cockpit-auth-tailscale.spec
sudo dnf install ~/rpmbuild/RPMS/noarch/cockpit-auth-tailscale-*.rpm \
                 ~/rpmbuild/RPMS/x86_64/cockpit-auth-tailscale-proxy-*.rpm

# Set up Tailscale Serve
tailscale serve https / http://127.0.0.1:9091

# Configure and test
systemctl enable --now tailscale-cockpit-proxy
# Access via Tailscale URL
```

---

## Conclusion

**Yes, this absolutely can and should be an external package!**

The proxy-based approach provides:
- Clean separation from Cockpit core
- Zero modifications required
- Easy packaging and distribution
- Simple user installation

The total external package is ~500 lines of code plus documentation, making it very maintainable and focused.
