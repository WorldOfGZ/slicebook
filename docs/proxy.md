# Proxy and HTTPS

At home, Slicebook works over plain HTTP, with nothing in front. You need HTTPS when it is reachable from the
Internet, to send links to people elsewhere, or to
[install it as an application](projects.md#install-it-as-an-application) on a phone.

HTTPS comes from something in front of Slicebook: a proxy that you run, or a tunnel. Whatever you choose:

1. **Slicebook needs a name of its own**, such as `prints.example.com`. It cannot live in a folder of another
   site, such as `example.com/prints`.
2. The proxy sends two headers: `X-Forwarded-Proto`, which tells Slicebook that the browser uses HTTPS, and
   `X-Forwarded-For`, with the address of the visitor.
3. No limit has to be raised. Files are sent in pieces, which get smaller by themselves when something refuses
   them.
4. Then follow [After that](#after-that), whose settings are in the interface.

## Examples

Those for Caddy, nginx and Traefik were tried with Slicebook. The others follow the documentation of each product:
[tell us](https://github.com/WorldOfGZ/slicebook/issues/new/choose) if one does not work.

### Caddy

Caddy gets and renews the certificate by itself, and sends both headers.

```
prints.example.com {
    reverse_proxy 127.0.0.1:8020
}
```

### nginx

```nginx
server {
    listen 443 ssl;
    server_name prints.example.com;
    ssl_certificate     /etc/ssl/prints.example.com.pem;
    ssl_certificate_key /etc/ssl/prints.example.com.key;

    # Files come in pieces of 8 MB. With a lower limit they still pass, only slower.
    # A slicer sends a file in one go: for that, give its largest size, such as 500m.
    client_max_body_size 16m;

    location / {
        proxy_pass http://127.0.0.1:8020;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

### Nginx Proxy Manager

Add a proxy host with the scheme `http`, the address of the machine and the port `8020`, then ask for a
certificate. It sends both headers without any setting.

### Traefik

Labels for the `slicebook` service of `compose.yaml`, with the names of your own entry point and resolver:

```yaml
    labels:
      traefik.enable: "true"
      traefik.http.routers.slicebook.rule: Host(`prints.example.com`)
      traefik.http.routers.slicebook.entrypoints: websecure
      traefik.http.routers.slicebook.tls.certresolver: letsencrypt
      traefik.http.services.slicebook.loadbalancer.server.port: "8020"
```

### Cloudflare Tunnel

No port to open on your router. Add a
[published application](https://developers.cloudflare.com/tunnel/get-started/) to your tunnel, with the service
`http://slicebook:8020` if `cloudflared` runs in the same Docker network, or `http://<address of the machine>:8020`.

- Cloudflare decrypts what goes through: it can see your files, your passwords and your links. That is how the
  service works, and a choice to make knowingly.
- A slicer that [sends a file](projects.md#send-from-a-slicer) does it in one go, and the free plan stops at 100 MB. At home, give the slicer the
  local address.
- It adds the script of its Web Analytics to pages by default. Slicebook forbids it, so it does not run, but turn it
  [off](https://developers.cloudflare.com/web-analytics/get-started/) to keep the console of the browser clean.

### Tailscale

For you and the people of your tailnet, without anything on the Internet:

```bash
tailscale serve --bg 8020
```

Slicebook is then at `https://<machine>.<tailnet>.ts.net`, with a certificate. Public links only open for people who
are in the tailnet. [Funnel](https://tailscale.com/kb/1223/funnel) opens that address to everyone.

## After that

Open Slicebook at its new address, then go to **Settings > Server**:

| Setting | What to give |
| --- | --- |
| **Connection** | Nothing to change. It must say "HTTPS, encrypted". If it does not, the proxy does not send `X-Forwarded-Proto` |
| **Public address** | `https://prints.example.com`. Public links start with it, also when you make them at home |
| **Trusted proxies** | The address of the proxy. The window says from which address the server sees you: if it is the one of the proxy, add it |

![The settings of the server behind a proxy: the connection is encrypted, the public address is given](images/settings-server.webp)

Without the last one, everyone seems to come from the proxy. The activity log is then of no use, and one visitor
who types wrong passwords slows everyone down.

- A proxy in a container has an address that changes. Give its Docker network instead, such as `172.19.0.0/16`:
  `docker network inspect <network>` shows it.
- Only add proxies. Whoever connects from a trusted address can pretend to come from anywhere.

### Close the direct way

If the proxy runs on the same machine, port 8020 does not have to answer to everyone. In `compose.yaml`:

```yaml
    ports:
      - "127.0.0.1:8020:8020"
```

If it is in the same Docker network, remove `ports` altogether, and use `slicebook:8020` as the address in the
examples.

## Your own sign-in in front

Authelia, Authentik, Cloudflare Access, a simple password: you can ask for one more sign-in before Slicebook. Leave two
paths out of it. Everything else can stay behind.

- **`/s/*`** is where public links are, where a slicer gets the file that you open in it, and where it
  [sends its own](projects.md#send-from-a-slicer). Slicebook checks the link, the address or the token by itself.
- **`/icons/*`** only holds the icon of Slicebook. An iPhone asks for it without saying that you are signed in, and the
  application would have no icon on the home screen. If it is there already, remove it, then add it again.

With nginx, for a simple password:

```nginx
    location / {
        auth_basic "Private";
        auth_basic_user_file /etc/nginx/users;
        # ... and the lines of the example above
    }
    location ~ ^/(s|icons)/ {
        # ... the lines of the example above, without a sign-in
    }
```

With Traefik, a second router without the middleware:

```yaml
      traefik.http.routers.slicebook.middlewares: my-sign-in
      traefik.http.routers.slicebook.service: slicebook
      traefik.http.routers.slicebook-share.rule: Host(`prints.example.com`) && (PathPrefix(`/s/`) || PathPrefix(`/icons/`))
      traefik.http.routers.slicebook-share.entrypoints: websecure
      traefik.http.routers.slicebook-share.tls.certresolver: letsencrypt
      traefik.http.routers.slicebook-share.service: slicebook
```

With Cloudflare Access, add `/s/*` and `/icons/*` to the
[public path overrides](https://developers.cloudflare.com/cloudflare-one/access-controls/applications/http-apps/self-hosted-public-app/)
of the application.

[API tokens](api.md) are refused by such a sign-in, unless it lets `/api/*` through too. A token is a sign-in of its
own: Slicebook still refuses whoever has none.

When that sign-in ends while a page is open, Slicebook says so and offers to sign in again. What you were typing stays.
Slicebook itself keeps a browser signed in for 30 days after its last visit: a shorter time in front asks more often.
Cloudflare Access asks every 24 hours, unless you change the
[session duration](https://developers.cloudflare.com/cloudflare-one/access-controls/access-settings/session-management/)
of the application.

## Good to know

- **HSTS is up to you.** Slicebook never sends `Strict-Transport-Security`, which would also cut the plain HTTP
  services of the same machine. Add it in the proxy if all of them use HTTPS.
- Neither Spoolman nor your printers have to be reachable from outside. The server asks them, not the browser.
- A proxy has its own logs, usually with addresses and full public links.
- `/api/v1/health` answers without an account, for a tool that watches your services. Open pages ask it too, to know whether
  Slicebook is there.
