# M17 FastEmbed A1 redirect diagnosis and policy 1.1

Prepared: 2026-11-26  
Status: **OFFLINE CORRECTION ONLY — no acquisition authority**

## Immutable inputs and diagnosis

Consumed A1 execution `m17-fastembed-a1-20261126-v1` remains immutable. Its
evidence-file SHA-256 is
`8fa5eef22224c4eaf06caaa02e1a1e53f9843b5a1fe346dc847ce0be4e7243be`
and canonical evidence SHA-256 is
`73cc9d43266ac554ae27382cacc939bfecaa8c5a0f8c5a617255738f0374ffb3`.
The runner made one `model.onnx` request, retained zero bytes, and stopped with:

```text
A1 download redirect is outside the bounded allowlist
```

Policy 1.0 generated that single message from one compound condition:

```text
redirect_count > 3 OR target scheme != https OR target hostname not in the five-name allowlist
```

Therefore the exact rejected URL, hostname, and individual predicate are not
recoverable from retained evidence. It would be incorrect to claim a specific
CDN hostname. The exact diagnosable defect is that the five-name host predicate
treated every other first-hop signed content location as invalid and collapsed
that outcome with scheme and redirect-count failures.

Installed Hugging Face Hub 1.33.0 does not maintain a fixed list of CDN/storage
hosts. Its metadata resolver follows same/Hub-host redirects, stops at the first
off-Hub `Location`, treats that location as the signed content URL, and removes
authorization before content download. The locally inspected sources are:

| Source | SHA-256 |
| --- | --- |
| `huggingface_hub/constants.py` | `7b846aeb03e6381c6143fe0026df84ef0465d83f43ea41dcc9ad65cfa09ee67c` |
| `huggingface_hub/utils/_http.py` | `ab545e4c1510a46d53f5af069d922fd7c45268bfeabc3186b69db516dccd20fb` |
| `huggingface_hub/file_download.py` | `2ee4e4898858191f67bbcd3667c4ceb3a699cacfecefc5ab69c07e638ab7ca58` |

This is source inspection only. No request was made to determine the historical
target, and policy 1.1 does not retroactively alter the valid STOP.

## Policy 1.1 correction

Policy 1.1 retains the exact commit, repository, five files, byte/digest gates,
three-redirect maximum, timeout, and no-retry behavior. It changes only redirect
target authorization:

1. The first source URL must be the exact HTTPS
   `huggingface.co/Qdrant/all-MiniLM-L6-v2-onnx/resolve/<pinned-commit>/<allowed-file>?download=true`
   URL, without credentials, fragment, or nonstandard port.
2. Existing exact Hub/content hosts remain allowed.
3. After zero or more exact trusted-host redirects, the first off-Hub transition
   may select one external signed-content hostname. It must be a syntactically
   valid DNS hostname over HTTPS, with no credentials, fragment, IP literal, or
   nonstandard port.
4. Later redirects may remain on that exact selected hostname or return to an
   exact trusted host. A different second external hostname is rejected.
5. Authorization on an external transition is rejected. The A1 request has no
   authorization header, and no credential is forwarded off-Hub.
6. Final response validation accepts only an exact trusted host or the single
   external hostname selected by the validated chain.

Every failure has a categorical bounded reason: source mismatch, redirect
limit, non-HTTPS target, missing/invalid host, credentials, port, fragment,
external authorization, or unauthorized host transition. Reasons never retain
the signed URL, query, hostname, or credentials.

Content trust does not move to the redirect host. A future acquisition still
must enforce the R1 byte sizes, ONNX LFS SHA-256, four Git blob identities, and
new SHA-256 for all five files before PASS.

## Boundary

Policy 1.1 is a reusable offline component only. It is not wired into the
consumed runner, does not create a new A1 identity, and grants no cleanup,
network, download, cache, A2, or reconstruction authority. A future acquisition
requires a new runner-bound plan/checkpoint, a fresh approval, and explicit
handling of the retained empty staging directory. The consumed approval,
evidence, runner, and core must remain byte-identical.

## Offline validation

| Artifact | SHA-256 |
| --- | --- |
| `src/kri/model_acquisition_redirect.py` | `1b7f2ffe20db150951f5f12a3abf0b14113a809786d3131d8230b0e5e8d759de` |
| `tests/test_model_acquisition_redirect.py` | `6f5958352dca7a889ea4caab1a3b60b851d526855d49ef4dfc54afe2590c972c` |

Nineteen focused policy tests pass with 100% statement and branch coverage.
They exercise the exact pinned source, trusted normalization, one external
selection, same-host continuation, trusted return, every categorical structural
STOP, a second external host, unauthorized source, authorization leakage,
final-response validation, and the three-redirect bound using only synthetic
URLs and direct handler calls. The complete offline suite passes with 733 tests
and repository-wide 100% statement and branch coverage. Ruff, formatting,
strict mypy, and `git diff --check` pass.

The consumed A1 core, CLI, approval, and evidence retain their original hashes.
The retained snapshot contains no files or links, both cache roots remain
absent, and no network request, download, retry, cleanup, or A2 operation ran.
