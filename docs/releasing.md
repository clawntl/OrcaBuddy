# Releasing

For maintainers.

## Make a release

1. On GitHub open **Actions > Release > Run workflow**, on the default branch.
2. Pick the version step:

   | Step | From v0.5.2 |
   |---|---|
   | patch (default) | v0.5.3 |
   | minor | v0.6.0 |
   | major | v1.0.0 |
   | current | `__version__` as it is, for a version you already set by hand |

3. Type release notes, or leave them empty to have them generated from the pull requests and commits.
4. Run it.

The run tests the code, writes the version to `__version__` in `src/orca_bambuddy/orca_adapter.py`, commits
*Release X.Y.Z*, and creates the release with `orca_bambuddy_any.whl` attached. It changes nothing when the
version is already released, when the step would go below a `__version__` you set by hand (pick *current*), or
when the branch got new commits during the run.

Two other ways need `__version__` raised and pushed first:

- Push a tag: `git tag v0.6.0 && git push origin v0.6.0`.
- Publish a release in the GitHub UI, or with `gh release create v0.6.0 --notes "..."`.

A tag that does not match `__version__` fails before anything is created. Each version is released once.

### Why the file name has no version

OrcaSlicer identifies a locally installed plugin by its file name. Settings, storage, permissions and the
printer presets all refer to it, so a name with a version would lose them on every update. `_any` is the
suffix OrcaCloud requires for "every operating system".

## Publish on OrcaCloud

[OrcaCloud](https://cloud.orcaslicer.com) is OrcaSlicer's plugin registry. Plugins listed there can be found
with **Browse plugins** in OrcaSlicer and updated from the Plugins dialog.

Once:

1. Sign in, open **Plugins > Shared Plugins** and click **+**.
2. Upload `orca_bambuddy_any.whl`, and `assets/listing.png` as the image. Write the description; the README's
   introduction and feature list work well.
3. Set the **Version** (`X.Y.Z`), the **Type**, and 2.5.0-alpha or later as **Compatible OrcaSlicer Version**.
   Add tags, tick **Public Plugin**, and click **Create plugin**.
4. To publish later versions from GitHub, open **Edit plugin > GitHub publishing** and connect this repository.
   Then set the repository variable `ORCACLOUD_PUBLISH` to `true` in **Settings > Secrets and variables >
   Actions > Variables**. No secret is needed: the workflow signs in with GitHub's OIDC token.

From then on each release is uploaded too, with its notes as the changelog. Without the connection, use **Edit
plugin** to replace the file, raise the version and add the changelog.

The image is rendered from its source with
`inkscape assets/listing.svg -o assets/listing.png -w 1024 -h 1024`.
