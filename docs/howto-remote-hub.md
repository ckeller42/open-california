# How to set up the remote hub (broker, bridge, app)

**From anywhere: step 2 of 2** · Before: a satellite that is [on your WiFi and paired](howto-esp-wifi-setup.md).
[LoRa](howto-lora-remote-setup.md) is optional.

With the **remote hub** you see your van on your phone from anywhere, and you switch the heater and camping
mode. You build it once, with your own free accounts:

- An MQTT **broker** passes messages between the satellite and your phone. They are encrypted from end to
  end: the broker cannot read them.
- **Your own copy of the remote app** runs on your phone. You need your own copy because the app may only
  contact the broker that it was built for.
- **Only for LoRa:** a small program, the **bridge**, brings the satellite's LoRa messages to the broker
  when the van has no WiFi.

| Your van has | Do |
| --- | --- |
| WiFi with internet | sections 1, 2 and 3 |
| WiFi and the LoRa module | sections 1 to 4 |
| only LoRa, and you only want to read values | not this page: the [LoRa guide](howto-lora-remote-setup.md) is enough |

Every step has a **Check** that proves it. Do not go on when a check fails. **Check in the console** marks
something that the vendor's web page may name or place differently today.

## What you need

- The satellite on the van's WiFi and paired, and a phone.
- A computer with `git`, `python3`, and `node` with `npm`. The commands are for a Linux or macOS terminal.
- A free account at [EMQX Cloud](https://cloud-intl.emqx.com) (the broker) and one at
  [Cloudflare](https://dash.cloudflare.com) (your copy of the app, and the bridge).
- Only for LoRa: the LoRa module, and an account and application at The Things Network, as in the
  [LoRa guide](howto-lora-remote-setup.md#1-the-things-network-console).
- A **van name**: letters, digits, `_` and `-` only. The examples use `van1`.
- A safe place for passwords, for example your password manager. The steps call it **your secret store**.

**No `*` in any value of the Hub form** (van name, broker address, users and passwords): the van's code uses
`*` as its separator, and the satellite refuses such a value. `openssl rand -hex 16` makes safe passwords.

Never put a password or key into a chat, a file in the repository or a command line. The steps below type
them at a prompt or pass them through a pipe.

## How it fits together

![System context: the phone app talks to the EMQX broker over sealed MQTT; the satellite reaches the broker over the van's WiFi, or sends LoRa uplinks through TTN and the Cloudflare Worker, which seals them for the broker; LoRa commands go from the app through TTN to the satellite; the data key moves once through the hub QR](assets/remote-hub-context.svg)

Blue is the internet path: the satellite and the app exchange sealed frames through the broker, end to end. Amber is the LoRa path: uplinks go through TTN to the Worker, which seals them for the broker; the four LoRa commands go from the app to TTN and down to the satellite. Green is the key exchange: the data key moves once, through the hub QR on the satellite's screen. The same links as a flowchart:

````{spec} Remote hub system context
:id: S_HUB_CONTEXT_FLOW
:links: R_FW_REMOTE_HUB, R_HUB_BRIDGE, R_UI_REMOTE_APP, R_FW_LORA

```mermaid
flowchart LR
    ESP["Satellite (ESP)"] ---|"WiFi: sealed MQTT frames (wss), both ways"| BROKER[("EMQX broker")]
    APP["Remote app (phone)"] ---|"sealed MQTT frames (wss), both ways"| BROKER
    ESP -->|"LoRa uplink"| TTN["The Things Network"]
    TTN -->|"webhook, X-OC-Secret"| BRIDGE["Cloudflare Worker (bridge)"]
    BRIDGE -->|"uplink sealed with the data key"| BROKER
    APP -->|"LoRa command, FPort 20 (command key)"| TTN
    TTN -->|"downlink"| ESP
```
````

- **Topics** (`<van>` is the van name): `oc/<van>/online` (presence, last will), `oc/<van>/state`
  (retained), `oc/<van>/req`, `oc/<van>/res`, `oc/<van>/lora/<fport>` (the bridge's sealed uplinks).
- **Sealing:** every WiFi frame is AES-128-GCM with the van's **data key**: `ver | dir | nonce(12) |
  ciphertext | tag(16)`, nonce = `dir | random(7) | counter(4)`. The data key is made on the
  satellite and leaves it only in the hub QR, in its file copy (the satellite page's **Download app file**:
  `POST /api/hub_app`, local only) and in the
  [settings backup](firmware.md#settings-backup-r_fw_settings_backup) (`POST /api/backup`, local only: keep
  that file private). The broker carries ciphertext.
- **Over the hub** only `GET /api/*` and `POST /api/command` work. Every write to the settings
  answers `403 local_only`: **settings change only in the van's WiFi.**
- **LoRa commands** (heater on or off, camping mode on or off) are 15 bytes on FPort 20, sealed by
  the app, sent directly to TTN with the command key of the LoRa setup. The app allows at most 8 per
  rolling 24 hours. It waits 30 seconds for a WiFi answer before it uses LoRa.

**Who can read what.** LoRa uplinks are **not** sealed on the air: LoRaWAN encryption only, so TTN
can read the values. The bridge seals them with the data key before the broker, and the data key is a
Cloudflare secret. So **TTN and Cloudflare can read the LoRa uplink values; the broker cannot.** The
WiFi path is end-to-end between the satellite and your phones; the broker sees only ciphertext. The
Worker holds the **full** data key, so whoever gets that Cloudflare secret (or the Cloudflare account)
can also open the WiFi state and send valid commands, like a phone: protect the Cloudflare account like
a phone, and rekey if it leaks. Not protected: when and how much the van sends, and a compromised phone.

**Why EMQX.** EMQX Cloud Serverless is the hosted broker that this page uses. HiveMQ Cloud Serverless is
no alternative: it accepts no new clusters (docs.hivemq.com, "Serverless end of life").

## Setup from zero

### 1. The broker: EMQX Cloud Serverless

1. Open the EMQX Cloud console (`https://cloud-intl.emqx.com`) and log in. Create a project if there is
   none.
2. Click **New Deployment** and choose the **Serverless** plan.
   **Check:** the form asks for a monthly spend limit.
3. Set the **spend limit to 0** and give the deployment a name. With 0, only the free quota
   applies and the deployment stops when it is used up (see [Inventory](#inventory)). Accept the
   terms and deploy.
   **Check:** the status becomes **Running** (a few minutes).
4. Open the deployment's **Overview**. Write down the **address** (the host name). Ports 8883
   (MQTT over TLS) and 8084 (WebSocket over TLS) are on by default.
   **Check:** the Overview shows the address and both ports.
5. Build the WebSocket URL: `wss://<address>:8084/mqtt`. The path `/mqtt` is the usual EMQX
   default: **check in the console** (the Overview or the connection guide). You need this URL
   for your copy of the app (section 2, without the path), in the satellite's Hub form (section 3) and,
   for LoRa, in the bridge (section 4).
   **Check:** you have the URL written down, with the address, port 8084 and the path.
6. Create **three credentials** under **Access Control > Authentication** (**check in the
   console**). Make long random passwords (`openssl rand -hex 16`, copy them from your own
   terminal into the console; keep them in your secret store, see [Secrets](#secrets)).
   `bridge` is only for LoRa; you can leave it out and add it later.

   | Credential | Used by | Needs |
   | --- | --- | --- |
   | `van` | the satellite | publish `oc/<van>/state`, `oc/<van>/res`, `oc/<van>/online`; subscribe `oc/<van>/req` |
   | `app` | every phone (it is in the hub QR) | subscribe `oc/<van>/online`, `oc/<van>/state`, `oc/<van>/res`, `oc/<van>/lora/+`; publish `oc/<van>/req` |
   | `bridge` | the Cloudflare Worker | publish `oc/<van>/lora/#` (retained) |

   **Check:** the console lists three users.
7. Add the **topic permissions** (ACLs) under **Access Control > Client Authorization** (**check in
   the console**; the page offers **+ Add** with a user name, a topic, an action
   Publish/Subscribe/Both and Allow/Deny). One rule per row of the table above, for the matching
   user name, with the van name in the topic. Then add a deny-all rule for **All Users** with topic
   `#`, action Publish and Subscribe, permission Deny, so that a user has only what is allowed.
   The documentation does not say whether user-name rules work on Serverless: **check in the
   console.** If they do not, the three credentials share all topics. Then the broker's ACL is not
   a second line of defence: the data stays sealed, but a leaked app password could publish where
   the van or the bridge publishes (availability, not secrecy). Write that in your notes.
   **Check** (after step 9, which introduces the test client): with the test client, logged in as `app`, publish to `oc/<van>/req` works and
   publish to `oc/<van>/state` is refused (ACL working), or note that it is not refused.
8. Retained messages: the satellite publishes `oc/<van>/state` and `oc/<van>/online` retained,
   and the bridge publishes `oc/<van>/lora/*` retained. **Check in the console** that the deployment
   accepts retained messages: publish a retained test message as `van`, subscribe with a new client
   and see it arrive at once.
9. Test the credentials with a WebSocket test client (the console's online test client, **check in the
   console**, or any MQTT client): connect to the URL of step 5 as `app`.
   **Check:** the connection is accepted. With a wrong password it is refused. The broker's certificate
   chains to DigiCert Global Root G2, which the satellite's CA bundle trusts (checked with
   `openssl s_client`).

### 2. Your copy of the app: Cloudflare

1. Get the project on your computer and install the tools:

   ```sh
   git clone https://github.com/ckeller42/open-california.git
   cd open-california
   (cd bridge && npm install)
   ```

   **Check:** `bridge/node_modules/.bin/wrangler --version` prints a version.
2. Log in to Cloudflare. A browser window opens: allow the access.

   ```sh
   bridge/node_modules/.bin/wrangler login
   ```

   **Check:** `bridge/node_modules/.bin/wrangler whoami` shows your account.
3. Take the broker URL of step 1.5 **without the path**: `wss://<address>:8084`.
4. Build the app for your broker:

   ```sh
   python3 -m tools.build_remote --out _build/remote --hub-origin wss://<address>:8084
   ```

   **Check:** it prints `remote app written to _build/remote`.
5. Publish it. The first time, Cloudflare asks you to choose a subdomain for your account:

   ```sh
   bridge/node_modules/.bin/wrangler deploy --assets _build/remote --name oc-remote --latest
   ```

   **Check:** it prints your app address, `https://oc-remote.<your-subdomain>.workers.dev`. Open it in a
   browser: the page *Open California* says *No van on this phone yet*.

The app address is public, but the page holds no password and no data: a phone needs the van's code first.
To update the app later, run `git pull` and repeat steps 4 and 5.

### 3. The satellite and the phone

On the satellite's screen, each **3-second hold** shows the next screen, always in this order: the **app
QR** → **the van's code** → the **LoRa code** (only with LoRa on). A tap closes the screen, and so do 120
seconds. Light a dark screen with a tap first: the hold that wakes the screen does not count.

The **app QR** and the app link in the satellite's page open the address that you save as **App address** in
step 2. Without it they open the project's own copy at `https://open-california.github.io/`, which cannot
contact your broker.

1. **WiFi and pairing.** If the satellite is new, follow [How to put the ESP32 satellite on your
   WiFi](howto-esp-wifi-setup.md) first.
   **Check:** the satellite's page shows the camper unit as paired.
2. **The Hub form.** In the van's WiFi open the satellite's page, then **⋮ → Device status → Satellite
   settings**, card **Remote hub**. (The setup wizard shows the same form in its **Remote access** step.)
   Fill in the broker address `wss://<address>:8084/mqtt`, the van name, and the users and passwords of
   `van` and `app` from step 1.6. In **App address** put your app address from step 2.5. Tap **Save**.
   If the form has no field **App address**, [update the
   firmware](firmware.md#firmware-update-from-github-r_fw_ota), or open your app address by hand in step 3.
   **Check:** the status says **Connected**. If not, it says why: address not found, secure connection
   failed, login refused, or the broker does not answer.
3. **Install the app.** Open your app on the phone: hold the satellite's screen for 3 seconds and scan the
   **app QR** with the phone's camera, or type your app address. Check that the browser shows **your** address.
   Add the page to the home screen: on an iPhone in
   Safari with *Share* → *Add to Home Screen*, on Android in Chrome with ⋮ → *Install app*. The icon is
   called **OC Remote**. Do the next steps inside the installed app: on an iPhone it has its own storage, so
   a code that Safari read never reaches it.
   **Check:** OC Remote opens from its icon.
4. **The van's code.** In OC Remote open ⋮ and choose **Scan the van's code**. If the satellite still shows
   the app QR, hold its screen for 3 seconds **once**. If no QR shows, hold it for 3 seconds **twice**. Scan
   the code when **The van's code** shows.
   **Check:** the app shows the van with **WLAN** and a short age.
5. **Try it from outside.** Switch the phone to mobile data and switch camping mode on.
   **Check:** the app shows the answer within a few seconds.

Every further phone needs steps 3 and 4 only.

**The passwords from a file.** To avoid typing on the phone, make a file on the computer and open it in the
Hub form with **Load from file**. The tool asks the environment for the values; type them at the prompts:

```bash
export OC_HUB_VAN=van1 OC_HUB_VAN_USER=van OC_HUB_APP_USER=app
printf 'van password: '; read -rs OC_HUB_VAN_PASS; echo
printf 'app password: '; read -rs OC_HUB_APP_PASS; echo
export OC_HUB_VAN_PASS OC_HUB_APP_PASS
(umask 077; python3 -m tools.make_hub_file --url wss://<address>:8084/mqtt --app-url https://<your app address> > oc-hub.json)
```

Move `oc-hub.json` to the phone. It holds the passwords in plain text: delete it from the phone and the
computer after the form is saved. `python3 -m tools.make_hub_file --help` lists the options for LoRa.

````{spec} Remote hub setup order
:id: S_HUB_SETUP_ORDER_SEQ
:links: R_FW_REMOTE_HUB, R_FW_FIRST_FLASH, R_FW_PAIRING_WIZARD, R_FW_LORA_SETUP, R_UI_REMOTE_APP

```mermaid
sequenceDiagram
actor O as Owner
participant P as Phone
participant E as Satellite
participant C as Computer
Note over O,C: Before: the broker and your copy of the app (sections 1 and 2), and for LoRa a TTN account
rect rgb(245, 245, 245)
Note over C,E: First flash (howto-esp-first-flash)
C->>E: flash the firmware over USB
end
rect rgb(235, 242, 250)
Note over O,E: Satellite wizard (howto-esp-wifi-setup)
O->>P: scan the hotspot QR, join calictl-esp-XXXX
P->>E: WiFi step, then the second QR
O->>P: Pair the camper unit, Victron, sensors
O->>P: Remote access, over the internet - the Hub form
P->>E: POST /api/hub
E-->>P: Connected
O->>P: Remote access, over LoRa - the LoRa switch on
end
rect rgb(240, 248, 235)
Note over O,E: The remote app (still in Remote access)
O->>E: hold 3 s - the app QR
O->>P: camera, install, icon OC Remote
O->>E: hold 3 s again - the van's code
O->>P: OC Remote, Scan the van's code
O->>P: OC Remote, Set up LoRa - check the TTN key
O->>E: hold 3 s again - the LoRa code, scan it in OC Remote
end
rect rgb(235, 242, 250)
Note over O,E: Satellite wizard, back in Safari
O->>P: Next - Home - add this page, icon OC Van
O->>P: Done
end
rect rgb(250, 243, 232)
Note over O,C: The bridge (only for LoRa, section 4)
O->>E: show the van's code again
C->>C: zbarcam, wrangler secret put HUB_KEY
end
```
````

## The van setup in one picture

Steps 2 to 4 of section 3, and the first command over the hub.

````{spec} Remote hub van setup and first command
:id: S_HUB_VAN_SEQ
:links: R_FW_REMOTE_HUB, R_UI_REMOTE_APP

```mermaid
sequenceDiagram
actor O as Owner
participant P as Phone (remote app)
participant E as Satellite
participant B as EMQX broker
O->>E: wizard Remote access in the van's WiFi: wss URL, van name, van + app login
E->>E: make the data key once (KV hub_key)
E->>B: connect wss :8084 as van
E->>B: publish oc/‹van›/online, sealed oc/‹van›/state (retained)
E-->>O: step says Connected
O->>E: hold the screen 3 s
E-->>O: app QR: your app address
O->>P: scan it with the camera, install the app, icon OC Remote
O->>E: hold 3 s again
E-->>O: hub QR: OCH1*van*url*app user*app pass*key
O->>P: Scan the van's code
P->>B: connect wss as app, subscribe oc/‹van›/online, state, res, lora/+
B-->>P: retained sealed state
P->>P: open with the data key
P-->>O: van shows WLAN, short age
O->>P: switch heater or camping mode
P->>B: sealed req
B->>E: req
E->>B: sealed res
B-->>P: res, app shows the answer

```
````

### 4. LoRa: the bridge (optional)

Do this section only if your satellite has the LoRa module and sections 1 to 3 work. Without WiFi at the
van, its LoRa messages then reach the app through the broker, and the app can send commands over LoRa.

1. **LoRa in your app.** Follow the [LoRa guide](howto-lora-remote-setup.md): section 1 (The Things
   Network) and section 3 (Set up the van), **in your own copy of the app**, not in the project's. On the
   satellite, the LoRa code is now the third screen.
   **Check:** the app says **The van has the keys.**
2. **The bridge's settings.** In `bridge/wrangler.toml` on your computer, set `VAN` to your van name,
   `BROKER_WSS` to `wss://<address>:8084/mqtt`, and `DEV_ID` to the van's **End device ID** in the TTN
   console. The bridge ignores every other device. These values are not secret, and you do not need to
   commit or push them.
   **Check:** `git diff` shows only these three values.
3. **Test it.** Go into the folder with `cd bridge` and run `npm test`. Stay in this folder for steps 4 to 8.
   **Check:** all tests pass.
4. **The webhook secret.** Make one with `openssl rand -hex 24` and keep it in your secret store. Then run
   the command below and paste the secret at the prompt. If it asks to create the Worker, answer yes.

   ```sh
   npx wrangler secret put WEBHOOK_SECRET
   ```

5. **The broker user.** Run `npx wrangler secret put BROKER_USER` and type the `bridge` user of step 1.6.
6. **The broker password.** Run `npx wrangler secret put BROKER_PASS` and paste the `bridge` password.
7. **The data key.** The satellite made this key, and the bridge needs it to encrypt the LoRa values. Take it
   from the satellite's [settings backup](howto-log-and-backup.md) straight into the bridge, on a computer in
   the van's WiFi. The key is not shown and not saved in a file:

   ```sh
   curl -s -X POST -H 'Content-Type: application/json' -d '{"confirm":true}' \
     http://<satellite IP>/api/backup |
     python3 -c 'import sys,json,base64;print(base64.b64decode(json.load(sys.stdin)["kv"]["hub_key"]).hex(),end="")' |
     npx wrangler secret put HUB_KEY
   ```

   If `python3` reports a `KeyError`, the satellite has no hub yet: do section 3 first, then run this again.
   **Check:** `npx wrangler secret list` names `WEBHOOK_SECRET`, `BROKER_USER`, `BROKER_PASS` and `HUB_KEY`.

   Another way is the computer's camera with `zbarcam` (package `zbar-tools`): show the van's code on the
   satellite and run the command below. Do not read the code with a normal scanner app: it would show the
   password and the key, and keep them in its history.

   ```sh
   zbarcam -1 --raw --nodisplay | cut -d'*' -f6 | tr -d '\r\n' | npx wrangler secret put HUB_KEY
   ```

8. **Publish the bridge.** Run `npx wrangler deploy`.
   **Check:** it prints the bridge's URL, `https://oc-bridge.<your-subdomain>.workers.dev`, and
   `curl -i https://oc-bridge.<your-subdomain>.workers.dev/ttn` answers `405`.
9. **The TTN webhook.** In the TTN console open your application and choose **Integrations > Webhooks > Add
   webhook > Custom webhook** (**check in the console**). Fill in:
   - ID: for example `oc-bridge`; format: **JSON**; base URL: the bridge's URL of step 8.
   - **Additional headers:** `X-OC-Secret` with the webhook secret of step 4.
   - **Enabled event types:** only **Uplink message**, with the path `/ttn`. No TTN API key goes to the bridge.

   **Check:** the [smoke test](#smoke-test-per-link) 2 passes.

### The infrastructure setup in one picture

Sections 1, 2 and 4, with the keys that move between the services.

````{spec} Remote hub infrastructure setup
:id: S_HUB_INFRA_SEQ
:links: R_HUB_INFRA, R_HUB_BRIDGE

```mermaid
sequenceDiagram
actor O as Owner
participant S as Your secret store
participant E as EMQX console
participant C as Cloudflare (wrangler)
participant T as TTN console
O->>E: Serverless deployment, spend limit 0
E-->>O: host, wss URL :8084/mqtt
O->>E: logins van, app, bridge
O->>S: keep the three passwords
O->>E: topic permissions on oc/‹van›/
O->>C: wrangler login
O->>C: build the app for the broker, deploy oc-remote
C-->>O: your app address
Note over O,C: section 3 sets up the satellite and the phone
opt LoRa
O->>C: wrangler.toml: VAN, BROKER_WSS, DEV_ID
O->>S: WEBHOOK_SECRET (openssl rand)
S->>C: secret put WEBHOOK_SECRET
S->>C: secret put BROKER_USER, BROKER_PASS (bridge login)
O->>C: secret put HUB_KEY, from the satellite's backup
O->>C: wrangler deploy
C-->>O: bridge URL /ttn
O->>T: webhook: bridge URL, header X-OC-Secret = WEBHOOK_SECRET
end
```
````

## Next step

The hub is set up. Run the [smoke tests](#smoke-test-per-link) once, then use the app. The rest of this page
is for later: limits, keys, a lost phone and repairs.

## Smoke test per link

Without LoRa, do tests 1 and 3 only.

1. **Satellite → broker.** The Hub card says **Connected**. In the EMQX console (or the test client
   logged in as `app`) subscribe to `oc/<van>/online` and `oc/<van>/state`. Then `oc/<van>/online`
   shows `1` and `oc/<van>/state` arrives about every 30 s as binary (sealed). The `app` user has only
   the topics of its row in step 1.6. The broker refuses a wildcard such as `oc/<van>/#` for it without
   an error, and the client then gets no messages. Fail: wrong address, wrong `van` credentials (the card
   says **Not connected**) or the broker is stopped (see [Recovery](#recovery)).
2. **TTN → bridge → broker.**
   1. Open `npx wrangler tail` in a terminal (see [Bridge logs](#bridge-logs)).
   2. In the TTN console simulate an uplink on FPort 2 for the van's device (**Messaging >
      Simulate uplink**, **check in the console**), or wait for a real uplink.
   3. Expect a `POST /ttn` with status `204`, and a new retained message on `oc/<van>/lora/2`.
   `401`: the header value differs from `WEBHOOK_SECRET`. `500`: the secret is missing or shorter than
   16 characters, `HUB_KEY` is not 32 hex, or `DEV_ID` is empty or still `SET-ME`. `502`: the broker refused the
   bridge's connection or did not answer in 5 seconds (`bridge` credential, `BROKER_WSS`). `400`: the
   body is not a TTN uplink. `204` but no new message on `oc/<van>/lora/2`: the bridge publishes with
   QoS 0, so the broker does not report a publish that its ACL refuses; check the topic permission of
   the `bridge` credential (step 1.7). The same answer comes for an uplink of a device other than
   `DEV_ID`.
   A check without TTN, which asks for the secret without showing it; `400` means that the secret is
   right and the body is empty:

   ```sh
   printf 'webhook secret: '; read -rs OC_WEBHOOK_SECRET; echo
   curl -i -X POST <Worker URL>/ttn -H "X-OC-Secret: $OC_WEBHOOK_SECRET" -d '{}'
   ```

3. **App → broker → satellite.** In the app, switch the **air heater** or **camping mode** while the
   phone is on mobile data (not the van's WiFi). The app shows the answer within a few seconds.
   Fail: the app shows "Key changed: scan the van's code again" (rekeyed, scan again) or "No connection to the
   hub" (broker or `app` credential).
4. **LoRa command.** Turn off the satellite's WiFi (or block the broker), switch camping mode in the
   app. After 30 seconds the app sends it over LoRa and says **Sent over LoRa.** The satellite acts
   after its next downlink window (class C, usually seconds). If its camper link rests, the satellite
   wakes it and holds the command for up to 120 seconds after its arrival; the console log then says
   `lora: command ... waits for the camper link`, and at the end `-> 5` (accepted) or `dropped`. Remember the budget of 8 per 24 hours:
   do not repeat this test needlessly.

## Bridge logs

`cd bridge && npx wrangler tail` streams the Worker's requests live: one line per webhook call with
its status. The bridge **logs nothing else** by design: no payload, no key, no error detail. Filter
with `npx wrangler tail --status error` (failed calls), `--format pretty` or `--search 401`
(**check `npx wrangler tail --help`**). `tail` shows only live traffic; there is no history on the free
plan unless you turn on Workers Logs in the dashboard (**check in the console**).

## Where each key goes

| Key | Made in | Put into | Copy kept in |
| --- | --- | --- | --- |
| EMQX login `van` | EMQX console (step 1.6) | the satellite's Hub form | your secret store |
| EMQX login `app` | EMQX console (step 1.6) | the satellite's Hub form; the van's code carries it to every phone | your secret store |
| EMQX login `bridge` | EMQX console (step 1.6) | Worker secrets `BROKER_USER` and `BROKER_PASS` (steps 4.5 and 4.6) | your secret store |
| Topic permissions | EMQX console (step 1.7) | nothing else | not secret |
| `HUB_KEY` (the data key) | the satellite, at the first save of the Hub form | the van's code, scanned by every phone; Worker secret `HUB_KEY` (step 4.7) | no copy: the satellite holds it, also in its settings backup |
| `WEBHOOK_SECRET` | your computer (step 4.4) | Worker secret `WEBHOOK_SECRET` and the TTN webhook header `X-OC-Secret` (step 4.9) | your secret store |
| `VAN`, `BROKER_WSS`, `DEV_ID` | your choice; `DEV_ID` is the TTN device ID | `bridge/wrangler.toml` (step 4.2) | not secret |
| Cloudflare access | `wrangler login`, or an API token (**My Profile > API Tokens**, template *Edit Cloudflare Workers*) | your computer; the token in `CLOUDFLARE_API_TOKEN` | your secret store (the token) |
| TTN full-rights API key | TTN console, the application's **API keys** | the app, **Set up LoRa**, once; the app deletes it after the setup | none |
| TTN read key and command key | the app, during the LoRa setup | the phone; the app sends them to the satellite over LoRa | the phone and the satellite only |
| LoRaWAN AppKey and transfer key | the satellite, when its LoRa screen opens | the LoRa code; from there the app registers the AppKey at TTN | the satellite and TTN |

## Inventory

| Service | Where | What it does | Free-tier limit and what happens at the limit |
| --- | --- | --- | --- |
| EMQX Cloud Serverless | your deployment `<address>`, port 8084 (wss) | the broker | 1 M session minutes and 1 GB traffic a month (EMQX pricing page). With spend limit 0 the deployment stops when the quota is used (**check in the console**); the app then shows no connection and LoRa through the bridge also stops. |
| Cloudflare Worker `oc-remote` | `https://oc-remote.<your-subdomain>.workers.dev` | your copy of the app | The app opens offline from its cache. |
| Cloudflare Worker `oc-bridge` (LoRa) | `https://oc-bridge.<your-subdomain>.workers.dev/ttn` | TTN webhook → sealed MQTT | Workers free plan: a daily request limit (**check in the Cloudflare docs**). Over the limit the van's LoRa values stop reaching the app; WiFi is not affected. |
| TTN application (LoRa) | TTN console, cluster `eu1` | LoRaWAN network, webhook, command downlinks | Fair use: about 30 s of uplink airtime and 10 downlinks a day per device. The app counts 8 commands per 24 h. |

There is no self-hosted fallback. If the hosted hub is down, the app says so.

## Secrets

What each secret can do, and how to change it. Where each one is made and put in:
[Where each key goes](#where-each-key-goes).

| Name | What it can do | How to change it |
| --- | --- | --- |
| `van` password | publish the van's topics, read `req` | New password in the EMQX console, then in the Hub form. |
| `app` password | read the van's topics, publish `req` (messages still need the data key) | New password in the EMQX console, then in the Hub form; then every phone scans the van's code again. |
| `bridge` password | publish `oc/<van>/lora/#` | New password in the EMQX console, then `npx wrangler secret put BROKER_PASS`. |
| `WEBHOOK_SECRET` | make the bridge accept a message (it can feed the app false LoRa values) | A new value with `npx wrangler secret put WEBHOOK_SECRET`, and the same value in the TTN webhook's header. |
| `HUB_KEY` (the data key) | read the van's data, send valid commands | [Rekey](#lost-phone-or-leaked-key-rekey). |
| TTN read key and command key | read the van's LoRa messages; send the four LoRa commands | [You lost a phone](howto-lora-remote-setup.md#you-lost-a-phone). |
| LoRaWAN AppKey | join the van to TTN | Forget LoRa on the satellite (`lora forget`) and do the LoRa setup again. |

## Recovery

### Lost phone or leaked key (rekey)

A phone with the hub QR can read the van's WiFi data and send commands until the data key changes.

1. Change the `app` password in the EMQX console and in the satellite's Hub card (the old password is
   in the lost phone).
2. In the satellite's **Satellite settings**, card **Remote hub**, tap **New data key** and confirm
   (only in the van's WiFi). The satellite makes a **new data key**; the van's code changes. Old
   phones stop working: the app says "Key changed: scan the van's code again".
3. On the satellite, hold the screen for 3 seconds, and again, until **The van's code** shows.
4. Scan it on every phone you keep (**Scan the van's code**).
5. With LoRa: put the new key into the bridge ([step 4.7](#4-lora-the-bridge-optional)). **If you skip this, LoRa values stop reaching
   the app**, because the bridge still seals with the old key.
6. For LoRa, follow also [You lost a phone](howto-lora-remote-setup.md#you-lost-a-phone) (new TTN keys).

The LoRa repair QR does **not** carry the hub data: every phone scans the hub QR.

### Rekey in one picture

The steps above, in order.

````{spec} Remote hub rekey
:id: S_HUB_REKEY_SEQ
:links: R_FW_REMOTE_HUB, R_HUB_INFRA

```mermaid
sequenceDiagram
actor O as Owner
participant B as EMQX console
participant E as Satellite
participant P as Kept phones
participant W as Cloudflare Worker
O->>B: change the app password
O->>E: Hub card: new app password
O->>E: Hub card: New data key, confirm
E->>E: new data key, lora_cmd_ctr = 0
O->>E: hold 3 s, again until the van's code shows
E-->>O: new hub QR
O->>P: Scan the van's code on each kept phone
O->>W: with LoRa, wrangler secret put HUB_KEY (step 4.7)
Note over P,E: the lost phone now has neither the key nor the login

```
````

### The free tier is used up

- **Broker (EMQX):** with spend limit 0 the deployment stops. Wait for the next month, or raise the
  limit in the console (this can cost money: **check the prices in the console** first). The
  satellite and the app reconnect when it runs again. Watch the usage in the console.
- **Worker:** wait for the next day, or move to a paid Workers plan.
- **TTN:** the daily airtime is not extendable; commands wait for the next day.

### Lost account or deleted deployment

- **EMQX deployment or account gone:** make a new deployment (section 1). The address changes, so
  change it in the Hub card, build and publish your copy of the app again (steps 2.4 and 2.5) and, with
  LoRa, change `BROKER_WSS` (`wrangler.toml`, then `wrangler deploy`). New credentials mean a new app password: every phone
  scans the hub QR again after the Hub card is saved. The data key can stay.
- **Cloudflare account gone:** sections 2 and 4 again. The app gets a new address: save it as **App address**
  in the Hub form, install the app again on
  every phone and scan the van's code. The bridge's URL changes too: change it in the TTN webhook.
- **TTN account gone:** the LoRa how-to again from section 1.

## Known limits

- LoRa frames carry no frame age: values are marked by their uplink time at TTN, not by
  when the van measured them.
- Replay protection after a satellite reboot rests on the 120-second time check, so the satellite
  runs commands over the hub only once it has valid SNTP time. Before that it answers them with
  "The van has no network time yet"; reads still work. It ignores a retained request.
- A LoRa command that the satellite cannot run within 120 seconds of its arrival (its camper link
  does not come up) is dropped. It is also dropped when LoRa is switched off or forgotten, when the
  data key changes, or when a newer command from WiFi runs first. The app has already said
  **Sent over LoRa.**; only the console log shows it.
- The LoRa repair QR (`OCR1`) carries no hub data: every phone scans the hub QR (`OCH1`).
- TTN and Cloudflare can read LoRa uplink values (see above); the broker cannot. The Worker's secret is the
  full data key: a leak of the Cloudflare account counts as a lost phone (rekey).
- Settings (WiFi, hub, pairing, firmware update) work only in the van's WiFi.
- Over LoRa only heater and camping mode, on or off, at most 8 commands per rolling 24 hours.
- The free tiers have no service level agreement. EMQX Serverless can stop at its quota.
