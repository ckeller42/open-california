# Publish the project's remote app

This page is for the maintainers of `ckeller42/open-california`. They publish the project's copy of the
remote app at `https://open-california.github.io/`. That copy works with LoRa alone for everybody, and with
one remote hub: the broker it was built for. To set up a hub for your own van, follow
{doc}`howto-remote-hub` instead.

## Set up the publish job

The publish job in `ckeller42/open-california` writes to a second repository, so it needs a key for
it. That key can change the app on every phone, so it gets the narrowest scope GitHub offers: a deploy
key on the Pages repository only, kept in an environment that only `remote-v*` tags can use, and those
tags only you can create.

1. Create the repository `open-california/open-california.github.io` (public) with a first commit on
   `main`, for example a README. The publish job clones branch `main`, so the branch must exist.
   GitHub serves a `<org>.github.io` repository on Pages by itself (branch `main`, folder `/`).
   **Check:** `gh api repos/open-california/open-california.github.io/pages --jq .source` shows
   `main` and `/`.
2. Protect that repository's `main` against force-push and deletion (the publish job only adds
   commits):

   ```sh
   gh api -X POST repos/open-california/open-california.github.io/rulesets --input - <<'J'
   {"name":"main: no force-push, no delete","target":"branch","enforcement":"active",
    "conditions":{"ref_name":{"include":["~DEFAULT_BRANCH"],"exclude":[]}},
    "rules":[{"type":"deletion"},{"type":"non_fast_forward"}]}
   J
   ```

3. Make the environment `remote-app` in `ckeller42/open-california` that only tags `remote-v*` can
   use, and let only admins create, move or delete those tags:

   ```sh
   R=ckeller42/open-california
   gh api -X PUT repos/$R/environments/remote-app --input - <<'J'
   {"deployment_branch_policy":{"protected_branches":false,"custom_branch_policies":true}}
   J
   gh api -X POST repos/$R/environments/remote-app/deployment-branch-policies -f name='remote-v*' -f type=tag
   gh api -X POST repos/$R/rulesets --input - <<'J'
   {"name":"remote-v tags: admin only","target":"tag","enforcement":"active",
    "conditions":{"ref_name":{"include":["refs/tags/remote-v*"],"exclude":[]}},
    "bypass_actors":[{"actor_id":5,"actor_type":"RepositoryRole","bypass_mode":"always"}],
    "rules":[{"type":"creation"},{"type":"update"},{"type":"deletion"},{"type":"non_fast_forward"}]}
   J
   ```

4. A new organization blocks deploy keys. Allow them (the organization has only this repository):
   `gh api -X PATCH orgs/open-california -F deploy_keys_enabled_for_repositories=true`.
   Then make a deploy key that can write to the Pages repository only, and store its private half
   as the environment secret, without a copy on disk:

   ```sh
   d=$(mktemp -d)
   ssh-keygen -t ed25519 -N '' -C oc-remote-app -f "$d/k"
   gh repo deploy-key add "$d/k.pub" -R open-california/open-california.github.io --allow-write --title remote-app
   gh secret set REMOTE_APP_DEPLOY_KEY -R ckeller42/open-california --env remote-app < "$d/k"
   shred -u "$d/k"; rm -rf "$d"
   ```

   **Check:** `gh secret list -R ckeller42/open-california --env remote-app` names
   `REMOTE_APP_DEPLOY_KEY`, `gh secret list -R ckeller42/open-california` does **not**, and
   `gh repo deploy-key list -R open-california/open-california.github.io` shows `remote-app` with
   write access.
5. Set the broker origin (the broker URL without the path) in the same environment. The build
   puts it into the page's `connect-src`, accepts only `wss://<host>[:<port>]`, and the job stops if
   it is missing:

   ```sh
   gh variable set OC_HUB_ORIGIN -R ckeller42/open-california --env remote-app --body 'wss://<address>:8084'
   ```

   **Check:** `gh variable list -R ckeller42/open-california --env remote-app` shows `OC_HUB_ORIGIN`.
6. Push `main` first if it has commits that `origin/main` lacks: the workflow stops with "tag is not on main" for a tag on a commit that is not on
   `origin/main`. Then tag that commit and push the tag (workflow `.github/workflows/remote-app.yml`):

   ```sh
   git tag remote-v1 && git push origin remote-v1
   ```

   **Check:** the run `remote-app` of that tag is green (`gh run list -R ckeller42/open-california`),
   and `https://open-california.github.io/` opens the app. A later release uses `remote-v2` and so on.

## Release a new version

```sh
git tag remote-v2 && git push origin remote-v2      # a commit that is on main; count up
```

The bridge of the project's hub is deployed from `bridge/` with `npx wrangler deploy`; run `tools/ci.sh bridge`
first.

## Secrets and settings

| Name | Place | What it can do | How to change it |
| --- | --- | --- | --- |
| `REMOTE_APP_DEPLOY_KEY` | secret of the environment `remote-app` (tags `remote-v*` only); the public half is the deploy key of the Pages repository | write to the Pages repository only | Step 4 again with a new key, then delete the old deploy key (`gh repo deploy-key delete`). |
| `OC_HUB_ORIGIN` | variable of the environment `remote-app` (not a secret: it is in the page) | the broker origin in the page's `connect-src` | `gh variable set --env remote-app`, then a new tag. |

If the Pages repository is lost, do the setup again.

## Automate the broker

Instead of the click path in {doc}`howto-remote-hub`, create the deployment with the EMQX Platform
API (`POST {platform}/deployments`, with the platform's base URL from the EMQX API documentation and
the platform API key as credential, read from your secret store, never typed into the command line). The body
holds `platform`, `region`, `connections` 1000, `tps` 1000, `deploymentType` `"serverless"`,
`deploymentVersion` `"v5"`, `projectID` and `freeTrial` `false`. The `201` answer shows
`spec.spendLimit` 0 and `spendLimitAction` `"stop"`: check both before you go on. Serverless exposes
only port 8084 (wss) and 8883 (mqtts), and the host looks like `<id>.ala.<region>.emqxsl.com` (an
example format: take the real host from the answer or the Overview). The deployment API
(`https://<host>:8443/api/v5`) needs a deployment API key, and the Platform API cannot make one for
Serverless: make it in the console. The path `/mqtt` stays **check in the console**.

The EMQX platform API key can automate the console steps. It belongs in your secret store as
`EMQX_API_KEY` and `EMQX_API_SECRET` (names only). This page does not depend on it.
