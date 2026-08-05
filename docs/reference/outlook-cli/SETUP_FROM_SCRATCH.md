# Personal Outlook mail with Microsoft Graph: setup from scratch

This is the shortest tested path from an empty repository to a Python CLI that
can connect to one personal Outlook account, read mail, download attachments,
and send mail.

Use the `outlook-inbox/` code as the source of truth. The repository's
`user-auth/` folder was the tutorial starting point; it is not the final setup.

## 1. Use this project structure

Create an `outlook-inbox/` folder and use these files:

```text
outlook-inbox/
├── config.cfg
├── requirements.txt
├── tests/
│   └── ...
├── outlook_inbox/
│   ├── __init__.py
│   ├── __main__.py
│   ├── auth.py
│   ├── cli.py
│   ├── config.py
│   ├── files.py
│   ├── graph.py
│   └── state.py
└── scripts/
    ├── graph-delegated-permissions.json
    └── provision-app.sh
```

The complete versions are already in this folder. Do not put a real client ID
in `config.cfg`; the provisioning script writes it to the Git-ignored
`config.dev.cfg` file.

Git must ignore these local files:

```gitignore
config.dev.cfg
.state/
downloads/
```

## 2. Install the prerequisites

You need:

- Python 3.10 or newer;
- Azure CLI (`az`);
- a personal Microsoft account with an Outlook mailbox;
- access to a Microsoft Entra tenant where your Azure CLI account can create an
  app registration.

Sign in to Azure CLI and confirm the tenant in which the app will be created:

```bash
az login
az account show --query '{tenantId:tenantId,user:user.name}' --output table
```

The Azure CLI account creates the app registration. The personal Outlook user
signs in to the app later; they do not have to be the same account.

## 3. Create the correct Microsoft Entra app registration

For a personal Outlook account, the app must have this exact shape:

- supported account type: `PersonalMicrosoftAccount`;
- application type: public client;
- authentication authority used by Python: `consumers`;
- client secret: none;
- service principal: none for this personal-account-only registration;
- Microsoft Graph delegated permissions:
  - `User.Read`;
  - `Mail.ReadWrite`;
  - `Mail.Send`.

`Mail.ReadWrite` allows reading and changing mailbox items, but it does not
allow sending. `Mail.Send` is a separate permission.

The permission IDs are recorded in
[`scripts/graph-delegated-permissions.json`](scripts/graph-delegated-permissions.json):

| Permission | Delegated permission ID |
|---|---|
| `User.Read` | `e1fe6dd8-ba31-4d61-89e7-88639da4683d` |
| `Mail.ReadWrite` | `024d486e-b451-40bb-833d-3e66d98c5c73` |
| `Mail.Send` | `e383f46e-2787-4529-855e-0e479a3ffac0` |

Run the idempotent provisioning script:

```bash
cd outlook-inbox
chmod +x scripts/provision-app.sh

SIGN_IN_AUDIENCE=PersonalMicrosoftAccount \
APP_NAME=msgraph-outlook-inbox-personal-python \
OVERWRITE_CONFIG=true \
./scripts/provision-app.sh
```

The script creates or updates one app registration, enables public-client flow,
sets the delegated permissions, skips the unsupported service-principal step,
and writes `config.dev.cfg` like this:

```ini
[azure]
clientId = <application-client-id-created-by-the-script>
tenantId = consumers
graphUserScopes = User.Read Mail.ReadWrite Mail.Send
tokenCacheName = msgraph-outlook-inbox
allowUnencryptedTokenCache = false
```

No resource group, Azure Function, storage account, redirect URI, client secret,
or certificate is needed for this local delegated CLI.

## 4. Create the Python environment

From `outlook-inbox/`:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -s tests -v
python -m outlook_inbox doctor
```

`doctor` should show:

```text
Tenant: consumers
Scopes: User.Read Mail.ReadWrite Mail.Send
```

## 5. Sign in and grant consent once

Run:

```bash
python -m outlook_inbox login
```

Open the exact verification URL printed by the command, enter the displayed
code, sign in with the personal Outlook account, and approve the permissions.
Do not assume the page is always `microsoft.com/devicelogin`; personal-account
flows can return `microsoft.com/link`. Device codes are short-lived and can only
be used for the flow that created them.

After login:

- the access and refresh tokens are kept in the operating-system credential
  store;
- `.state/authentication-record.json` stores only the account selector and uses
  owner-only file permissions;
- later CLI processes normally sign in silently.

Run `python -m outlook_inbox login` again if you change the requested scopes,
switch accounts, or need fresh consent.

## 6. Verify the live connection

First check the signed-in account and read the inbox:

```bash
python -m outlook_inbox profile
python -m outlook_inbox inbox --limit 5
```

Copy a message ID from the inbox output. Quote Graph IDs because they can contain
characters that the shell may interpret:

```bash
python -m outlook_inbox show '<MESSAGE_ID>'
python -m outlook_inbox attachments '<MESSAGE_ID>'
python -m outlook_inbox download-attachments '<MESSAGE_ID>'
```

Downloads go to the ignored `downloads/` directory by default. Filenames are
cleaned, existing files are not overwritten, and new files use owner-only
permissions.

Validate a new outgoing message without sending it:

```bash
python -m outlook_inbox send \
  --to you@example.com \
  --subject 'Microsoft Graph test' \
  --body 'This is a dry run.' \
  --dry-run
```

Then send a real test to an address you control:

```bash
python -m outlook_inbox send \
  --to you@example.com \
  --subject 'Microsoft Graph test' \
  --body 'The Outlook connection works.'
```

Check Sent Items for one matching message. Graph returns `202 Accepted` when it
accepts the message for processing; this is not a final delivery guarantee. The
CLI deliberately does not retry an uncertain send because that could create a
duplicate.

Small outgoing attachments are supported:

```bash
python -m outlook_inbox send \
  --to you@example.com \
  --subject 'File test' \
  --body 'See the attachment.' \
  --attach example.pdf
```

This implementation limits direct outgoing attachments to less than 3 MiB per
file and in total. Larger files need the Microsoft Graph draft and upload-session
flow, which is not implemented here.

## 7. Know where each operation is implemented

| File | Responsibility |
|---|---|
| [`outlook_inbox/__main__.py`](outlook_inbox/__main__.py) | Entry point for `python -m outlook_inbox`. |
| [`outlook_inbox/cli.py`](outlook_inbox/cli.py) | Defines commands, validates message input, and routes each command. |
| [`outlook_inbox/config.py`](outlook_inbox/config.py) | Loads and validates `config.cfg`, `config.dev.cfg`, and environment overrides. |
| [`outlook_inbox/auth.py`](outlook_inbox/auth.py) | Runs device-code authentication and persists the account/token cache safely. |
| [`outlook_inbox/graph.py`](outlook_inbox/graph.py) | Calls Microsoft Graph to read, download, update, move, send, and run inbox delta queries. |
| [`outlook_inbox/files.py`](outlook_inbox/files.py) | Writes downloaded attachments safely. |
| [`outlook_inbox/state.py`](outlook_inbox/state.py) | Stores the inbox delta cursor used by `watch`. |
| [`scripts/provision-app.sh`](scripts/provision-app.sh) | Creates or updates the Entra app registration and local configuration. |

The main Graph calls in `graph.py` are:

```text
GET   /me
GET   /me/mailFolders/inbox/messages
GET   /me/messages/{message-id}
GET   /me/messages/{message-id}/attachments
GET   /me/messages/{message-id}/attachments/{attachment-id}/$value
PATCH /me/messages/{message-id}
POST  /me/messages/{message-id}/move
POST  /me/sendMail
GET   /me/mailFolders/inbox/messages/delta
```

## 8. Avoid the mistakes from the first attempt

- Do not use an `AzureADMyOrg` app for a personal Outlook account. Use a separate
  `PersonalMicrosoftAccount` registration and the `consumers` authority.
- Do not create a client secret for this device-code CLI. It is a public client.
- Do not try to create a service principal for a personal-account-only app.
- Do not hardcode the device-login page. Display the verification URL returned
  by Microsoft for the current flow.
- Do not leave a placeholder or malformed client ID in configuration. It must be
  the Application (client) ID from the app registration.
- Do not expect `Mail.ReadWrite` to permit sending. Add and consent to
  `Mail.Send` separately.
- Do not keep tokens in a normal project file or print access tokens. Use the OS
  token cache and keep `.state/` out of Git.
- Do not automatically retry an ambiguous send request. Check Sent Items first.

## Official references

- [Azure CLI app registration commands](https://learn.microsoft.com/en-us/cli/azure/ad/app)
- [Microsoft device-code flow](https://learn.microsoft.com/en-us/entra/identity-platform/scenario-desktop-acquire-token-device-code-flow)
- [Microsoft Graph permissions](https://learn.microsoft.com/en-us/graph/permissions-reference)
- [List messages](https://learn.microsoft.com/en-us/graph/api/user-list-messages?view=graph-rest-1.0)
- [Get attachment contents](https://learn.microsoft.com/en-us/graph/api/attachment-get?view=graph-rest-1.0)
- [Send mail](https://learn.microsoft.com/en-us/graph/api/user-sendmail?view=graph-rest-1.0)
