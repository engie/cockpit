// Simple reverse proxy for Cockpit behind Tailscale Serve
// Converts Tailscale-User-Login header to Authorization: Tailscale-SSO header
//
// Build: go build -o tailscale-cockpit-proxy tailscale-cockpit-proxy.go
// Usage: ./tailscale-cockpit-proxy -listen 127.0.0.1:9091 -backend 127.0.0.1:9090

package main

import (
	"encoding/base64"
	"flag"
	"log"
	"net/http"
	"net/http/httputil"
	"net/url"
	"strings"
)

var (
	listenAddr  = flag.String("listen", "127.0.0.1:9091", "Address to listen on")
	backendAddr = flag.String("backend", "127.0.0.1:9090", "Cockpit backend address")
)

type tailscaleTransport struct {
	transport http.RoundTripper
}

func (t *tailscaleTransport) RoundTrip(req *http.Request) (*http.Response, error) {
	// Check for Tailscale-User-Login header
	tailscaleUser := req.Header.Get("Tailscale-User-Login")

	if tailscaleUser != "" {
		log.Printf("Tailscale user detected: %s", tailscaleUser)

		// Only set Authorization if not already present
		if req.Header.Get("Authorization") == "" {
			// Base64 encode the user email
			encoded := base64.StdEncoding.EncodeToString([]byte(tailscaleUser))
			authHeader := "Tailscale-SSO " + encoded

			req.Header.Set("Authorization", authHeader)
			log.Printf("Set Authorization header for Tailscale user")
		}
	}

	return t.transport.RoundTrip(req)
}

func main() {
	flag.Parse()

	// Parse backend URL
	backendURL, err := url.Parse("http://" + *backendAddr)
	if err != nil {
		log.Fatalf("Invalid backend address: %v", err)
	}

	// Create reverse proxy
	proxy := httputil.NewSingleHostReverseProxy(backendURL)

	// Wrap the transport to inject our header transformation
	originalTransport := proxy.Transport
	if originalTransport == nil {
		originalTransport = http.DefaultTransport
	}
	proxy.Transport = &tailscaleTransport{transport: originalTransport}

	// Custom director to preserve WebSocket connections
	originalDirector := proxy.Director
	proxy.Director = func(req *http.Request) {
		originalDirector(req)

		// Preserve headers needed for WebSocket upgrade
		if strings.ToLower(req.Header.Get("Upgrade")) == "websocket" {
			req.Header.Set("Connection", "Upgrade")
		}
	}

	// Start server
	log.Printf("Tailscale-Cockpit proxy starting...")
	log.Printf("Listening on: %s", *listenAddr)
	log.Printf("Proxying to: %s", backendURL)
	log.Printf("Ready to accept Tailscale Serve connections")

	if err := http.ListenAndServe(*listenAddr, proxy); err != nil {
		log.Fatalf("Server failed: %v", err)
	}
}
