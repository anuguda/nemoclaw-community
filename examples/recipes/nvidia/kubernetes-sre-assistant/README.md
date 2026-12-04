<!--
  SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
  SPDX-License-Identifier: Apache-2.0
-->

# Kubernetes SRE Assistant

| Catalog field | Value |
| --- | --- |
| Description | Helps platform SREs inspect and scale Kubernetes or OpenShift workloads through a sandboxed Hermes agent whose cluster access flows only through a reviewed skill, an authenticated proxy, and RBAC with no delete verb, plus an opt-in controller that detects failures and applies tiered remediation. |
| Industry | ☁️ Cloud Services |
| Requirements | Kubernetes 1.33+ or OpenShift 4.20+ · Helm 3.14+ · Agent Sandbox controller · RWO StorageClass · model API-key Secret · privileged sandbox admission · repository clone for the kubernetes-deployer dependency |
| NemoClaw | N/A |
| Harness | Hermes 0.19.0 |
| OpenShell | 0.0.116 |
| Reviewed | 2026-09-04 |

An umbrella Helm chart that layers a Kubernetes SRE workflow onto the
[Kubernetes Deployer](../../../tools/kubernetes-deployer/README.md) tool. The
deployer runs the official NemoClaw-managed Hermes image behind an OpenShell
gateway; this recipe adds the reviewed `kubernetes-sre` skill, a bundled
OpenShift client, a policy-bounded HTTPS proxy in front of the cluster API, and
the RBAC that proxy uses. In the default `safe` mode the assistant can read
common non-secret resources cluster-wide and scale Deployments and
StatefulSets; it cannot read Secret contents, change RBAC, exec into Pods, or delete
anything. Broader no-delete access and the optional `llm-deploy`
model deployment skill are separate, acknowledged opt-ins. The chart consumes
the prebuilt managed image and never runs the NemoClaw CLI or bootstrap, hence
`NemoClaw: N/A`.

## Optional APF and CPU validation

The deployer's [APF operator workflow](../../../tools/kubernetes-deployer/README.md#optional-apf-governance)
also applies to this umbrella chart. Use root **`global.apf`** settings, not a
second independent gateway toggle. Render the SRE chart before signing so the
read-only skill/kubeconfig subpaths and proxy network policies are included.
Hermes remains the default; OpenClaw remains explicit and optional.

APF admission/signatures complement the SRE proxy and Kubernetes RBAC. They do
not semantically authorize every tool call or govern the separate auto-heal
controller's direct API actions. For a protected-advanced canary, configure
`global.sre.rbac.writeNamespaces` with only its model/test namespace. Cluster
reads remain available; writes outside that allowlist are rejected. Keep the
model namespace separate from the protected SRE release namespace.
The model namespace must also enforce restricted workload admission (Kubernetes
Pod Security `restricted`, or equivalent platform admission). A namespace write
allowlist alone cannot prevent privileged/hostPath Pods. Do not reuse the
privileged OpenShell supervisor namespace as the model target.

The optional `llm-deploy` skill now has an explicit `--runtime cpu`
path using a pinned llama.cpp image and the exact public
`Qwen/Qwen2.5-0.5B-Instruct-GGUF` Q4_K_M artifact. It uses no GPU resources or
HF credentials. The saved-plan hash, immutable model/image identity, namespace
and runner binding, expiry and final confirmation still apply. See the
[skill's CPU instructions](files/skills/llm-deploy/SKILL.md#cpu-only-validation-model).
A Ready Deployment is not proof of inference: validate an actual completion
through the chart-authorized model Service proxy.

Email delivery needs an approved SMTP host, sender, TLS mode and any required
credentials supplied through Secret references. Existing Slack integration or
an allowed recipient address alone does not provision email transport. Never
claim an email was delivered from a log-only or disabled notifier.

### CPU APF qualification (2026-10-29)

CPU-only APF/Hermes canaries were exercised on native Kubernetes 1.36.2 and
OpenShift 4.22.6. Agent reasoning used existing external inference providers;
the separate validation model was the local CPU-only Qwen recipe, not a
replacement SRE reasoning model. Existing operational/Slack releases were not
modified.

- Both agents read real cluster state and identified a deliberately unbound
  PVC's missing StorageClass from current events. No storage repair was applied;
  the empty, owned test claims were removed afterward. One native-agent proposed
  class patch was corrected: existing PVC `storageClassName` is immutable.
- Independent official `GetSandbox` readback verified Ed25519 provenance,
  approved revision, expiry and canonical policy digest on both platforms.
  Unsigned driver changes were denied without creating a Sandbox. Missing
  bearer authentication and an incorrect CA were rejected.
- An isolated APF outage on OpenShift denied new admission, rather than falling
  back to an unsigned policy. After restart the counter high-water mark remained
  1, and the audit file retained events older than the replacement Pod.
- Both 2Gi model PVCs bound; the CPU model served `2+2 equals 4.` through the
  authenticated Service proxy. Final installed skills on both platforms passed
  basic completion, tool-call and bounded Deployment readiness verification.
- Restricted admission in both model namespaces rejected a privileged Pod in
  server dry-run. Neither the agent nor model requested GPUs. APF governs the
  agent runtime; model Pods remain governed by Kubernetes RBAC/admission.

Follow-up governance review corrected two security semantics, then requalified
both live canaries with runtime build R5 and signed bundle revision 2:

- Bootstrap explicitly enables `providers_v2_enabled`. Official gateway readback
  confirmed it on both platforms; `GetSandbox` signatures and canonical spec
  digests passed again for revision 2.
- Effective `GetSandboxConfig` readback showed inspecting, enforced
  `inference.local` rules and L4-only private-CA SRE proxy endpoints.
  APF projection now rejects raw-TLS endpoints with unenforceable HTTP controls
  in both sandbox policies and native provider YAML.
- The reasoning provider remains gateway-side, not attached to the sandbox.
  Its APF profile is available, but this run does not claim an upstream-host
  provider layer was composed. See the deployer's managed-inference boundary.
- Both rebuilt agents performed fresh real cluster reads. Installed CPU-model
  completion and tool-call checks passed again; a forbidden inference path
  returned HTTP 403 from inside each sandbox.
- Native Helm revision 8 and OpenShift revision 13 completed with signed
  revision 2, retained storage/identities and reseeding disabled.

Single-request server-reported decode samples (8 completion tokens; not a load
benchmark or cross-platform performance comparison):

| Platform | Decode tokens/s | Decode ms/token | Cached prompt tokens |
| --- | ---: | ---: | ---: |
| Native Kubernetes | 92.43 | 10.82 | 0 |
| OpenShift | 83.10 | 12.03 | 31 |

Load concurrency, throughput saturation and streaming TTFT were not measured.
Local validation passed 120 deployer tests, 268 SRE tests, 336 APF Rust tests,
Helm lint and SPDX checks. Review was source/manual plus exercised negative
cases, not an independent penetration test.

Helm qualification: the native Helm 4.2.1 operation outlived its timeout and left
`pending-upgrade`. After that process exited on its own, a no-hook rollback and
Helm 4.2.3 upgrade with `--wait=legacy` completed the final retained-state bundle
cutover. No process cancellation or direct Helm-storage edit was used. Both
platforms subsequently exercised the installed final client/readiness code.

The follow-up native rollout exposed an OIDC issuer mismatch after a previously
CLI-only override was omitted. Persisting the exact discovery issuer,
`https://kubernetes.default.svc.cluster.local`, in the native deployment values
restored gateway/relay readiness. The OpenShift issuer remains its own discovered
value; do not copy one cluster's issuer to another. OpenShift image ownership
conflicts were resolved with explicit server-side field ownership on the isolated
canary release, not by replacing unrelated resources.

On 2026-10-30, the isolated OpenShift canary was requalified with signed APF
revision 3 and `nvidia/nvidia/nemotron-3.5-super-vl` through Inference Hub.
The Keychain credential was provisioned through a dedicated Kubernetes Secret,
not Helm values. Signature and canonical spec-digest verification passed.
Hermes read current CPU-model Pod state and reported Ready with no actual issue.
The existing deployment's bounded email helper was reused with one explicit
operator recipient, immutable report preview and confirmation token. The internal
SMTP relay accepted that one report; mailbox receipt was not independently
verified because Outlook MCP required authentication. The existing relay uses
unauthenticated internal SMTP on port 25, not TLS. Only its exact host/port and
Python binary were added to signed sandbox egress. No recurring email job was
enabled, and the temporary helper/report were removed afterward. This validates
one-time OpenShift delivery, not native Kubernetes email or a permanent scheduled
Hermes email integration.

Qualification limits: OpenClaw has compatibility tests, not a live qualification
from these runs. Do not treat these results as production HA, certificate renewal
or per-tool semantic authorization.

## Screenshot

![Sanitized local Helm validation showing the recipe checks passing](docs/images/kubernetes-sre-assistant-validation.png)

This sanitized terminal capture shows the recipe's reproducible local validation
result. The exact commands and searchable expected output are preserved in
[Verification](#verification).

## Architecture

![Kubernetes SRE Assistant architecture](docs/images/kubernetes-sre-assistant-architecture.png)

The deployer subchart (alias `deployer`) installs the OpenShell gateway, seeds
the retained Hermes state volume, creates the Sandbox, and publishes the Hermes
dashboard, OpenAI-compatible API, and terminal. This chart plugs into the
deployer's extension points:

```text
Hermes (sandbox) ── oc/kubectl + SRE_KUBECONFIG ──► HTTPS proxy (bearer token, private CA)
                                                        │ ServiceAccount, ClusterRole (no delete)
                                                        ▼
                                                  Kubernetes / OpenShift API
seed Job ── sre plugin: verify skill bundle, stage oc/kubectl, write kubeconfigs ──► state volume
```

- A **seed plugin** (`files/scripts/seed_sre.py`) runs inside the deployer's
  seed Job after the volume is claimed. It reassembles and verifies the skill
  archive, installs the skill trees read-only, stages the SHA-256-verified
  `oc`/`kubectl` binaries, and writes private kubeconfigs that point at the
  chart proxies.
- **Extra state mounts** present those files inside the sandbox as read-only
  subpaths under `/sandbox/.hermes` and `/chart-bin`.
- **Policy extensions** allow Hermes egress only to the exact proxy Service
  names, and a NetworkPolicy admits only Agent Sandbox Pods to the proxy ports.
- **Environment** tells the skill where the proxy and kubeconfig live.

## At A Glance

| Question | Answer |
| --- | --- |
| Category | NVIDIA Recipe |
| Contributor or provenance | NVIDIA |
| Use this when | A platform or SRE team wants a chat assistant that can answer cluster questions and perform bounded operations on Kubernetes or OpenShift without handing an agent a kubeconfig, cluster-admin, or delete rights. |
| You will get | Everything the Kubernetes Deployer provides (gateway, sandboxed Hermes, dashboard, API, terminal), plus the `kubernetes-sre` skill, a bundled OpenShift client, an authenticated cluster API proxy with `safe` or `broad-no-delete` RBAC, optional model deployment, metrics, and exact-resource model deletion, and an opt-in auto-heal controller that detects failure patterns and executes only allow-listed, risk-tiered remediations. |
| Runs on | Kubernetes 1.33+ or OpenShift 4.20+ with an Agent Sandbox controller and a ReadWriteOnce StorageClass. |
| Requires | Helm 3.14+, a clone of this repository (the deployer is a `file://` sibling dependency), privileged sandbox admission, a pre-created model API-key Secret, and the deployer's issuer-discovery decision. |
| Verified on | OpenShift 4.22.6 on amd64 with Kubernetes 1.35.5, Agent Sandbox controller v0.4.5, and OpenShell 0.0.116 (recipe 0.1.0 on deployer 0.4.0, safe mode, 2026-09-04). Also on a single-node kubeadm cluster, Kubernetes 1.36.2 on amd64 with Ubuntu 26.04 LTS and containerd 2.3.1, with the auto-heal controller in `assisted` mode (2026-09-11). Both re-verified on 2026-09-16 with OpenShift Client `4.20.38` staged through a re-seed. |
| Evidence level | Live end-to-end for OpenShift safe mode: seed plugin log, skill and client mounts inside the sandbox, an authenticated read through the proxy, a denied DELETE, and a Hermes answer to a cluster question. Live on standard Kubernetes for install and for the auto-heal loop, including one executed rolling restart that resolved a stale-configuration crash loop and one correct escalation of an unfixable one. Local/static for `broad-no-delete`, model deployment, metrics, and deletion. |
| Support and maturity | Experimental with best-effort community support. See the repository [support policy](../../../../SUPPORT.md). |
| External access, data, and actions | Everything the deployer does, plus: downloads the checksum-pinned OpenShift client archive; creates a ClusterRole and ClusterRoleBinding for the proxy identity; sends cluster resource data returned through the proxy to the configured model endpoint. Safe mode can scale Deployments and StatefulSets. Opt-ins can create and patch workloads, read monitoring data, or delete allowlisted model resources. |
| Start here | [Quickstart](#quickstart) |
| Confirm success | [Verification](#verification) |

## Pinned release inputs

- Kubernetes Deployer chart `0.4.0` (sibling `file://` dependency): NemoClaw
  `v0.0.117` managed Hermes `0.19.0` image and OpenShell `0.0.116`, all as
  immutable digests; see its README for the full list
- OpenShift Client: `4.20.38`; official amd64 and arm64 archives are selected
  by node architecture and verified against pinned SHA-256 checksums
- Helper image: immutable multi-architecture Python digest for the proxies and
  the client stager; the recipe builds no image
- Skill bundle: one deterministic xz/tar archive of the three NVIDIA-authored
  skill trees (storage installation is opt-in), split into size-bounded ConfigMap chunks; its digest is pinned
  in `values.yaml` (`global.sre.bundle.sha256`) and joins the Sandbox
  configuration identity

Changing `global.sre.cli.version` only restages the binary when the seed runs
again. The sandbox keeps its old mount until it is recreated. To change the
client version:

1. Stop the release's sandbox with `deployer.lifecycle.sandbox.desiredState=absent`
   and `deployer.lifecycle.sandbox.dangerousAcknowledgement=I_ACKNOWLEDGE_SANDBOX_DELETE`,
   as shown in [Teardown](#teardown). Do not uninstall the release. Deleting the
   sandbox ends its active Hermes sessions; wait until it is absent.
2. Upgrade with the matching client version, archive URLs, and checksums. Set
   `deployer.lifecycle.seed.runOnUpgrade=true` and
   `deployer.lifecycle.seed.dangerousAcknowledgement=I_ACKNOWLEDGE_SANDBOX_STOPPED`.
   Set `deployer.lifecycle.sandbox.desiredState=present` to recreate the sandbox
   after the seed completes.
3. After the upgrade, set `deployer.lifecycle.seed.runOnUpgrade=false` on later
   upgrades unless another reseed is required. Confirm the client version inside
   the recreated sandbox.

For a cluster outside the documented client-version skew, override
`global.sre.cli.version` plus both architecture URLs and checksums together
with the matching official OpenShift Client release. The chart never accepts an
unverified archive.

## Quickstart

The deployer is referenced as `file://../../../tools/kubernetes-deployer`, so
install from a clone of this repository and materialize the dependency first.
All deployer values live under the `deployer` key; the recipe's own values live
under `global.sre`.

```bash
git clone https://github.com/NVIDIA/nemoclaw-community.git
cd nemoclaw-community/examples/recipes/nvidia/kubernetes-sre-assistant
helm dependency build .

kubectl create namespace sre-assistant
kubectl -n sre-assistant create secret generic model-api-key \
  --from-literal=api-key='<model-api-key>'

# Standard Kubernetes
helm upgrade --install sre . \
  --namespace sre-assistant \
  -f values-kubernetes.yaml \
  --set deployer.agent.model.name='<model-name>' \
  --set deployer.agent.model.baseUrl='https://model-endpoint.example/v1' \
  --wait --timeout 20m

# OpenShift (pre-create the namespace; Helm reads its SCC UID range)
helm upgrade --install sre . \
  --namespace sre-assistant \
  -f values-openshift.yaml \
  --set deployer.agent.model.name='<model-name>' \
  --set deployer.agent.model.baseUrl='https://model-endpoint.example/v1' \
  --wait --timeout 20m
```

For a `WaitForFirstConsumer` StorageClass such as native Kubernetes
`local-path`, omit `--wait` from these commands. The post-install preparation
Job must first mount and bind the NemoClaw home PVC; waiting for that PVC before
running hooks creates a wait cycle. On Helm 4, explicitly use
`--wait=hookOnly`. The bootstrap hook waits for the gateway and Sandbox; verify
the resulting Pods and Sandbox after installation. On Helm 4.2.x, avoid the
default watcher strategy around hook cleanup; use `--wait=legacy` for classes
that bind immediately.

On a shared native Kubernetes node, other workloads using UID 1000 can exhaust
NemoClaw's per-user process limit before the agent starts. Where Kubernetes,
the container runtime, and storage support user namespaces, set
`deployer.openshell.server.enableUserNamespaces=true` to isolate the sandbox's
host identity. This preserves the managed image's process limit; it does not
enable the OpenShift profile. Recreate an existing Sandbox through the deployer
lifecycle after changing this setting.

Keep the release name at 40 characters or fewer and free of `api`, `key`,
`token`, `secret`, `password`, and `credential` segments; the chart derives
every resource name from it and NemoClaw rejects such segments inside the
sandbox environment. `values-kubernetes.yaml` and `values-openshift.yaml` are
the deployer profiles nested under `deployer`; they also carry the acknowledged
anonymous OIDC discovery binding the gateway needs (see the deployer README,
"Issuer discovery").

Helm NOTES prints the sandbox name, the port-forward and `gateway-token`
commands for the dashboard and API, and the terminal attach command when
`deployer.operatorClient.enabled=true`. Then ask, for example:

```text
Which Pods in sre-assistant are not Ready, and why?
Scale the deployment demo-api in team-a to 3 replicas.
```

The assistant inspects first, asks for confirmation before any change, and
refuses destructive requests with a human-reviewable command instead.

## What the assistant can do

### Safe mode (default)

`global.sre.rbac.mode=safe` grants the proxy identity read access to common
non-secret resources cluster-wide (Namespaces, Nodes, Pods and logs, Services,
Events, ConfigMaps, PVCs, workloads, Jobs, HPAs, Ingresses, Routes, KServe and
NIM resources, metrics) and write access only to the `/scale` subresource of
Deployments and StatefulSets. The proxy admits only `GET` and `PATCH`, and
additionally rejects Secret contents, ServiceAccount-token, exec, attach, port-forward,
pod-proxy, and node-proxy paths regardless of RBAC.

Hermes authenticates to the proxy with a random chart-managed bearer token
stored in retained state; the proxy's Kubernetes ServiceAccount token is
mounted only in the proxy Pod. Set `global.sre.proxy.authSecretRef.name` to
use an operator-provided Secret instead.

All sandbox-to-proxy traffic uses CA-verified HTTPS because Kubernetes clients
will not send bearer credentials to plaintext servers. By default Helm creates
and preserves a private CA plus a serving certificate covering the proxy
Service DNS names. Set `global.sre.proxy.tlsSecretRef.name` to use an
operator-managed `kubernetes.io/tls` Secret containing the configured
`ca.crt`, `tls.crt`, and `tls.key` keys. NemoClaw routes Hermes egress through
OpenShell's forward proxy; the recipe marks only its exact proxy Service
endpoints with OpenShell `tls: skip` so the private-CA session stays end to end.
OpenShell still enforces exact host, port, and binary policy, the proxy enforces
methods and paths, and NetworkPolicy limits the proxy ports to Agent Sandbox
Pods.

### Broader access

`-f values-broad-no-delete.yaml` (or `global.sre.rbac.mode=broad-no-delete`
with `I_ACKNOWLEDGE_CLUSTER_WIDE_NO_DELETE`) grants create, update, and patch
across API groups and lets the proxy admit `POST` and `PUT`. It still excludes
every delete verb and proxy `DELETE` request, and the proxy path denylist stays
in force. This mode can still cause outages or indirect privilege escalation
without DELETE; it is not recommended for production.

### Model deployment skill

`global.sre.llmDeploy.enabled=true` requires `broad-no-delete` and
adds the `llm-deploy` skill, which deploys models with NVIDIA Dynamo
or plain vLLM using only operator-approved, digest-pinned images. The chart
references an existing Hugging Face token Secret by name and key; neither Helm
nor Hermes reads, copies, changes, or deletes that Secret, and the one-time
downloader receives the key only through `secretKeyRef` with no mounted
ServiceAccount token.

Preflight checks the configured Secret's existence through the trusted API
proxy. Only a canonical GET of that exact namespace/name is accepted; the
proxy requests Kubernetes metadata and returns a constructed name/namespace
response without reading or forwarding the upstream body. Redirects are
rejected before following their target or reading their body. Secret list/watch,
other names, query parameters and writes remain blocked. A namespaced Role
grants the proxy identity `get` on the configured Secret; the sandbox never
receives that identity. This check does not validate the key or HF access:
the download Job's `secretKeyRef` and download result validate those.
The reference is optional by default (`hfTokenSecretRef.optional=true`): if the
Secret or key is absent, Kubernetes starts the downloader without `HF_TOKEN`
and it attempts an anonymous public-model download. Set `optional=false` for
an operator policy that requires the Secret before any download. Access-denied
or gated-model errors ask the operator to populate the referenced Secret and
accept the model's terms, then confirm a retry. Never paste credentials into
agent chat. Restricted/private planning metadata may also require approved
operator inputs; the token is never exposed to the planning scripts.

A failed download Job remains for 600 seconds after termination so its logs
can be inspected. Updating the Secret does not restart that Job. Until TTL
cleanup removes it, a confirmed retry returns
`model-download-retry-awaiting-cleanup` with a pending result rather than
replaying the previous authentication error. Wait for cleanup, then confirm
the retry; the agent receives no additional deletion permission.

The chart-owned, read-only `hf-token-intake.yaml` supplies the Secret name/key
to both preflight and the deployment wrapper. The wrapper rejects another
Secret name or namespace; only the downloader receives the token. These checks
constrain this skill's deployment flow. They do not prevent another authorized
workload in the namespace from mounting the same Secret. Kubernetes RBAC
cannot restrict Secret mounts by workload; use namespace isolation and
admission controls when that stronger boundary is required. The existing
`broad-no-delete` proxy identity retains its wider RBAC permissions, so proxy
enforcement remains the sandbox's boundary.

```yaml
global:
  sre:
    rbac:
      mode: broad-no-delete
      dangerousAcknowledgement: I_ACKNOWLEDGE_CLUSTER_WIDE_NO_DELETE
    llmDeploy:
      enabled: true
      targetNamespace: models
      hfTokenSecretRef:
        name: hf-token
        key: HF_TOKEN
        optional: true
```

On OpenShift, a Dynamo workload may require `anyuid`. The skill reports the
exact human-run `oc adm policy add-scc-to-user` command after an admission
failure; the skill and chart never grant that SCC or `cluster-admin`.

Measured Prometheus/Thanos telemetry is another opt-in
(`global.sre.llmDeploy.metrics.enabled=true`). It creates a separate
proxy identity that can issue only `GET` to the configured monitoring Service's
`query`/`query_range` paths. On OpenShift that identity receives the built-in
read-only `cluster-monitoring-view` role and trusts the injected service CA.
Standard Kubernetes clusters must point the values at a compatible HTTPS
Prometheus Service and set `metrics.caConfigMapRef.name` when its certificate is
not anchored in the helper image's system roots.

Namespace-scoped model deletion is a separate opt-in under
`global.sre.llmDeploy.deletion`. It requires the exact namespace,
`I_ACKNOWLEDGE_NAMESPACE_MODEL_DELETE`, and at least one exact
`apiGroup`/plural `resource`/`name` tuple in `allowedResources`. Every delete
RBAC rule uses Kubernetes `resourceNames`; namespace scope is never treated as
ownership. PVCs additionally require `deletePVCs=true`. Secret deletion is
always rejected and no cluster-scoped delete is granted.

```yaml
global:
  sre:
    llmDeploy:
      deletion:
        enabled: true
        namespace: models
        dangerousAcknowledgement: I_ACKNOWLEDGE_NAMESPACE_MODEL_DELETE
        allowedResources:
          - apiGroup: serving.kserve.io
            resource: inferenceservices
            name: my-model
```

## Autonomous remediation (opt-in)

The assistant above is interactive: a human asks, Hermes answers. The vendored
`sre-autoheal-agent` subchart adds the other half, a controller that watches
the cluster and acts without being asked. It is off by default; with
`autoheal.enabled=false` nothing renders.

It detects crash loops, pending pods, stuck terminations, stalled rollouts,
pending claims and not-ready nodes, asks an OpenAI-compatible model for a
diagnosis, then consults a policy engine before doing anything. Actions are
allow-listed and tiered:

| Tier | Actions | Behaviour in `assisted` mode |
| --- | --- | --- |
| SAFE | restart pod, rollout restart, delete evicted pods, notify only | executed automatically |
| MEDIUM | rollout undo, scale, bump memory limit, force delete pod, cordon, uncordon | only with an approval annotation on that workload |
| NEVER_AUTO | drain, approve CSR, fix image, probe, generic storage or config repair, grant RBAC, control-plane work | always escalated to a human |

Namespace scope, an opt-out label, flap detection, a cooldown, and per-cycle
and per-hour budgets apply on top. Policy mode is `observe`, `safe` or
`assisted`, and any mode that can act requires
`autoheal.dangerousAcknowledgement=I_ACKNOWLEDGE_CLUSTER_REMEDIATION`.
RBAC is a separate `read-only`, `safe` or `safe+nodes` profile, and a
remediating mode on a `read-only` role is refused at render time.

```bash
helm upgrade --install sre . -n nemoclaw-sre-assistant \
  -f values-kubernetes.yaml \
  --set autoheal.enabled=true \
  --set autoheal.llm.baseUrl='https://model-endpoint.example/v1' \
  --set autoheal.llm.model='<model-name>' \
  --set autoheal.agentConfig.policy.mode=assisted \
  --set autoheal.dangerousAcknowledgement=I_ACKNOWLEDGE_CLUSTER_REMEDIATION
```

Umbrella charts pass static subchart values, so the diagnosis endpoint cannot
be derived from `deployer.agent.model`; set it explicitly. Start at
`mode=observe` on a cluster you share. Watch what it decides with:

```bash
kubectl -n nemoclaw-sre-assistant logs deploy/<release>-autoheal -f
```

Every decision is recorded in the release's memory ConfigMap, which also drives
the learning that promotes or demotes an action for a recurring fingerprint.

### PVC expansion and manual KubeVirt guest follow-up

The separate storage controller is disabled by default. When enabled, its
default is recommendation mode: 85% usage sustained for 300 seconds recommends
15% growth. Automatic mode requires an explicit PVC target, opt-in label,
allowlisted expansion-enabled StorageClass, quota and safety checks, and global
remediation policy approval. This narrow PVC-expansion exception does not permit
generic storage repair or guest command execution.

Each automatic expansion reserves its global action budget in persistent
memory before submitting the PVC patch. A timeout or crash retains that
reservation until the rolling hourly window expires, including across other
PVCs and agent restarts. Successful submission is counted once. Unavailable
or unreadable incident memory blocks new automatic actions rather than
resetting the budget. File memory is flushed before replacement. Automatic
storage mode requires a single watch replica or CronJob concurrency `Forbid`;
the PVC UID/resourceVersion guard and operation annotation still apply.

For KubeVirt, the controller observes the mapped guest filesystem rather than
the host disk image. After verified PVC expansion it emails the admin with the
namespace, exact VM/PVC, original/requested/capacity sizes, mapped device,
filesystem and mount, and human follow-up. The admin confirms a usable backup
or snapshot and shares an approved procedure with the VM owner. Only current,
simple ext4/XFS partition mappings receive conditional command examples;
unknown, LVM, encrypted or unsupported layouts require manual inspection.
Failed or unverified PVC expansion never receives guest-resize commands.
Storage emails have no JSON attachment.

`agentConfig.storage.namespaces` can scope storage monitoring independently of
general workload detection. It accepts exact namespace names only and still
honors the global namespace policy. An empty list inherits
`agentConfig.scope.include_namespaces`; storage never silently monitors all
namespaces. Recommendation mode cannot resize or delete PVCs.

High/Critical workload escalations include up to the last 50 collected application
log lines inline, credential-redacted and capped at 12,000 characters. If logs
are unavailable, the email states that explicitly. The message includes the
attempt count, action result, failed verification, and read-only next checks;
there is no JSON dump or attachment. Only policy-eligible Deployment restarts
may repeat, up to three attempts with the configured retry delay. Safety-denied
or nonrepeatable actions do not receive three destructive retries.

See [application logs in escalation emails](docs/application-log-email.md) for
the Pod-log HTTP negotiation fix, required role-based access control (RBAC),
and checks that distinguish log collection, SMTP acceptance, and inbox delivery.

The agent never uses guest SSH, executes guest commands, patches DataVolumes,
or stops/reboots VMs. An OpenShift platform flag does not enable guest writes.
Monitoring continues after manual work, but untimestamped guest-agent data does
not certify recovery. Further growth stays locked until the admin verifies
recovery and reconciles the recorded operation; restart or email retry cannot
trigger another resize. Never clear the lock while CSI resize is outstanding.

See the [storage implementation ledger](docs/2026-10-05-storage-autoheal-plan.md)
for scoped configuration, recovery checks and cluster validation boundaries.

The controller reloads file-backed Kubernetes API tokens before each request,
so projected ServiceAccount token rotation does not require a restart. If the
file cannot be read or is empty, the request fails without reusing an old token.
An explicitly configured token value takes precedence over a token file.

Failed-Pod cleanup is limited to the Pods recorded in the approved finding;
it does not clean unrelated workloads in the same namespace. Pods that are no
longer in an eligible failed state are left unchanged.

Treat the release namespace as privileged. The agent's Python source is
mounted from a ConfigMap, so anyone who can edit ConfigMaps there can run code
with the agent's cluster-wide rights; the agent's own Role cannot modify that
ConfigMap. Pod log tails shown to the model are always credential-redacted and
are never written to the memory ConfigMap. `autoheal.llm.redactLogs=true` goes
further and omits them from the prompt entirely. A model-suggested pod name is
honoured only when it belongs to the failing workload, so text inside a
container's logs cannot redirect a restart to another pod.

## Read-only storage investigations (opt-in)

```yaml
global:
  sre:
    storageDiagnostics:
      enabled: true
```

This installs the first-party `kubernetes-storage` skill for either managed
Hermes or OpenClaw. It uses the existing authenticated SRE proxy and kubeconfig;
enabling it grants only the additional StorageClass/CephCluster metadata reads
needed in `safe` and `read-only` modes. It does not enable autoheal, PVC
expansion, node/guest execution, filesystem repair, or new write permissions.
The skill is read-only even when the separate chat proxy uses a write-capable mode.

Example inside an OpenClaw sandbox:

```bash
/usr/bin/python3 /sandbox/.openclaw/workspace/skills/kubernetes-storage/scripts/diagnose-storage.py \
  --namespace tenant-app --pvc data --ceph-namespace openshift-storage
```

Hermes uses `/opt/hermes/.venv/bin/python` and the corresponding script below
`/sandbox/.hermes/skills`. Namespace is mandatory; PVC is optional. Namespace
inventory defaults to 20 claims, with a maximum of 100. Over-limit collections,
missing claims, denied APIs, and unavailable evidence cannot produce a green
result. Exit codes are 0 for completed collection (inspect `state`), 1 for
unhealthy evidence, and 2 for incomplete/unverified collection.

Evidence covers PVC/PV UID binding, StorageClass behavior and expansion support,
consumer pods, resize conditions, exact-PVC events and optional last-reported
Ceph health. A Bound claim does not prove application I/O, and allocated capacity
is never represented as filesystem usage or free space. Follow the skill's
scope, evidence, hypothesis and human-approval workflow before proposing repairs.
Disabling the feature removes only its chart-owned skill during an acknowledged
re-seed/recreation; existing user workspace content remains.

### Scope and licensing

This first-party Kubernetes/ODF implementation uses bounded evidence collection,
separates diagnosis from action, classifies action scope and approval needs, and
requires verification after any separately authorized repair. Private skill
content, knowledge graphs, telemetry profiles and credentials are not bundled.
It does not install an external storage telemetry stack, change the runtime
image, or enable an additional agent policy engine.

## Skill bundle and seeding

Hermes integrations must preserve their policy-managed proxy and CA settings
when invoking code tools. Configure `terminal.env_passthrough` with the exact
operational proxy/CA variable names (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`,
`NO_PROXY`, their lowercase equivalents, `SSL_CERT_FILE`, `SSL_CERT_DIR`,
`REQUESTS_CA_BUNDLE`, and `CURL_CA_BUNDLE`), never credential wildcards or
`HF_TOKEN`. Ensure terminal shell initialization retains `/chart-bin` on PATH.
These are harness settings, not additional OpenShell network permissions.
Use installed scripts through the terminal tool instead of ad-hoc subprocess
networking, and retain final model deployment confirmation.

The model skill includes `scripts/plan-hf-gpus.py` for read-only HF revision,
GPU request headroom, node readiness, and hardware planning checks. If OpenShell
denies the direct HF `resolve/<revision>/config.json` GET, the planner retries
only the same-origin `/api/resolve-cache/models/<model>/<revision>/config.json`
endpoint using the revision fetched from the HF API. Keep that GET permitted
in the sandbox HF metadata policy; no wildcard network bypass or credential
dump is required. A denied cache request, invalid metadata, changed revision,
or changed recipe hash still blocks deployment. The planner does not apply
resources or authorize deployment. Runtime recipe resolution and final
confirmation remain separate requirements; an NVFP4 profile must match the
actual quantized repository, not an unquantized model with a similar name.
Explicit same-model hardware profile paths in the official catalog are also
planning evidence; runtime resolution must still validate the selected hardware
profile and pin the image digest before deployment.
Do not let an agent edit planners, validators, runtime defaults, or approval
hashes to make a blocked deployment pass.

The two skill trees under `files/skills/` are packaged by
`scripts/build-sre-skills-bundle.py` into one deterministic archive with a
manifest, split into ConfigMap chunks, and pinned by digest in `values.yaml`.
The builder injects the same cluster-safety contract into every packaged
`SKILL.md`; the source files stay reviewable and unmodified. Rendering fails
when `global.sre.bundle` disagrees with the committed files, so rebuild after
any skill change:

```bash
python3 scripts/build-sre-skills-bundle.py
```

The seed plugin reassembles the chunks in memory, rejects links, traversal,
unexpected roots, binary or cache artifacts, and digest mismatches, then stages
the trees at mode `0555` on the retained state volume. Changing the bundle
changes the Sandbox configuration identity, so an existing Sandbox must be
retired first (see [Teardown](#teardown)) and the upgrade run with
`deployer.lifecycle.seed.runOnUpgrade=true` and
`deployer.lifecycle.seed.dangerousAcknowledgement=I_ACKNOWLEDGE_SANDBOX_STOPPED`.

## Verification

**Evidence level:** contributor-reported live runs for OpenShift safe mode and
standard Kubernetes, including the bounded native Kubernetes checks below.
Full agent-driven GPU model deployment, metrics, and deletion have local/static
coverage only. The token-rotation and cleanup-scope fixes have local regression
coverage; they were not re-tested on a live cluster.

The 2026-10-27 optional-HF-token staging check on Kubernetes 1.36.2,
containerd 2.3.1, and Helm 4.2.1 confirmed:

- The chart installed in a separate namespace without the configured HF Secret.
  `local-path` storage required `--wait=hookOnly`; user namespaces isolated the
  sandbox identity from other processes on the shared node. The managed Hermes
  sandbox became Ready with its 512-process limit intact.
- The shipped download template downloaded public `sshleifer/tiny-gpt2`
  anonymously. A separate CPU inference Job used the same pinned stock vLLM
  image to load those files offline and generate text; it did not run the
  vLLM GPU-serving engine.
- Downloading gated `meta-llama/Llama-3.1-8B-Instruct` without a token returned
  `huggingface-authentication-required` with guidance to configure the referenced
  Kubernetes Secret and accept model terms, without printing vendor errors.
- A live `hermes --skills llm-deploy chat -q` request used cluster
  tools to read the inference Job and its logs, checked only the configured
  Secret's metadata, and returned `TOKENLESS_AGENT_CHECK_OK`. No HF Secret
  existed, and no Secret contents were returned to the agent.
- The node advertised shared GPU resources only; the existing model planner
  requires dedicated `nvidia.com/gpu`. This check does not validate GPU
  scheduling, a serving endpoint, or agent-driven model deployment.

The 2026-10-28 native Kubernetes recheck replaced the old Sandbox and reseeded
the fixed chart, then repeated anonymous download, CPU inference, and
metadata-only Secret checks. The installed deployment wrapper returned
`model-download-retry-awaiting-cleanup` for a retained failed Job instead of
replaying its authentication error. A permission-denied file-memory check on
the cluster host preserved the stored budget after access recovered. The
storage controller read the live `local-path` StorageClass and refused
unsupported expansion; the test PVC remained Bound at its original size.
High utilization was injected for this safety check, not measured from a full
volume. This is not evidence of successful CSI expansion. The revised
OpenShift profile was rendered locally, not deployed on a live OpenShift cluster.

The 0.1.0 evaluation on OpenShift 4.22.6 (safe mode, cluster-local model
endpoint) confirmed:

- `helm dependency build` followed by `helm upgrade --install ... -f values-openshift.yaml --wait`
  completes; the deployer seed Job log shows the `sre` plugin verifying the
  bundle, staging `oc` and `kubectl`, and writing the proxy kubeconfig.
- Inside the sandbox `/sandbox/.hermes/skills/kubernetes-sre/SKILL.md`,
  `/chart-bin/oc`, and `/sandbox/.hermes/sre-kubeconfig` are present read-only.
- `oc --kubeconfig "$SRE_KUBECONFIG" get pods -n <release namespace>` succeeds
  through the proxy, while `oc delete pod` through the same kubeconfig is
  refused by the proxy with `MethodNotAllowed` and `oc get secrets` is refused
  with `Forbidden`.
- `hermes --skills kubernetes-sre chat -q` asked which Pods run in the
  namespace and answered with the live Pod names followed by the requested
  `SRE_AGENT_OK` marker (two tool calls, four seconds).
- The deployer teardown sequence (`deployer.lifecycle.sandbox.desiredState=absent`)
  removed the Sandbox through the gateway, and the following `present`
  revision recreated it.

Run the local/static checks from this recipe directory:

Install PyYAML and cryptography in the Python environment used for these
checks. Model planning uses YAML; the APF tests exercise real TLS/signatures:

```bash
python3 -m pip install pyyaml cryptography
```

```bash
helm dependency build .
helm lint . --set deployer.openshell.agentSandbox.preflight.enabled=false \
  --set deployer.platform.serviceAccountIssuerDiscovery.preexistingAnonymousAccess=true
python3 -m unittest discover -s tests -p 'test_*.py'
python3 scripts/build-sre-skills-bundle.py
python3 ../../../../scripts/check_license_headers.py --check
helm template test . -f values-kubernetes.yaml --api-versions agents.x-k8s.io/v1alpha1 >/tmp/rendered.yaml
```

**Expected result:**

```text
Ran 269 tests
OK
```

**This verifies:** dependency wiring, the seed plugin contract and its
ownership behavior, bundle integrity, the proxy's method and path policy,
RBAC guardrails for every mode, acknowledgements for the opt-ins, package
contents, file-backed API token rotation, finding-scoped failed-Pod cleanup,
and that the deployer alone carries no SRE material.

**These local checks do not verify:** live token rotation or cleanup,
`broad-no-delete` mode beyond the bounded staging checks above, full GPU model
deployment, metrics, or deletion against a live cluster, production scale, or
availability.

## Teardown

Use the deployer's helm-driven sequence; only `helm` and `kubectl`/`oc` are
needed. Deleting the Sandbox ends its active Hermes sessions.

```bash
helm upgrade sre . --namespace sre-assistant --reuse-values \
  --set deployer.lifecycle.sandbox.desiredState=absent \
  --set deployer.lifecycle.sandbox.dangerousAcknowledgement=I_ACKNOWLEDGE_SANDBOX_DELETE \
  --wait --timeout 10m
kubectl -n sre-assistant get sandbox    # expect NotFound
helm uninstall sre --namespace sre-assistant
```

The retained Hermes state, gateway, and `nemoclawHome` PVCs, the proxy
credential Secret, and the private CA Secret stay behind by design; inventory
and delete them separately. The proxy ClusterRole and ClusterRoleBinding are
Helm-owned and removed by `helm uninstall`.

## Known Limitations

- Everything listed for the [Kubernetes Deployer](../../../tools/kubernetes-deployer/README.md#known-limitations).
- The recipe requires the chart-managed OpenShell gateway; existing-gateway
  mode is rejected because the sandbox must reach namespace-local proxies.
- The `file://` dependency needs a repository clone and `helm dependency build`;
  the recipe is not published as a standalone package.
- Release names are limited to 40 characters so every derived name fits.
- `broad-no-delete` can still cause outages or indirect privilege escalation
  and is not recommended for production.
- The model deployment skill, metrics proxy, and model deletion have render and
  unit coverage but were not exercised live by this contribution.

## Provenance and Support

This NVIDIA-authored recipe layers NVIDIA-authored skills onto the
NVIDIA-authored Kubernetes Deployer tool and the official NemoClaw, Hermes, and
OpenShell release artifacts without building custom images. It is experimental
and provided with best-effort community support under the repository
[support policy](../../../../SUPPORT.md).

The `charts/sre-autoheal-agent` subchart is vendored, not fetched. It is an
NVIDIA-authored chart whose upstream lives in the `hermes-nemo-skills`
repository under
`skills/operations/infrastructure/sre/sre-autoheal-agent`. The vendored copy
keeps its own Apache-2.0 SPDX headers. Local source changes reload file-backed
Kubernetes API tokens and limit failed-Pod cleanup to the current finding.
Through this recipe's values, the agent container image is repinned from the subchart's
mutable `3.12-slim` tag to the same immutable digest this recipe already uses
elsewhere. The agent is pure Python standard library and installs nothing at
start-up.

## Model deployment handoff

The installed `llm-deploy/scripts/preflight-model.py` saves the complete
verified deployment plan with its SHA-256 identity. After explicit final user
confirmation, `scripts/deploy-plan.py --plan PATH --approved-plan-sha256 HASH
--confirm` invokes the existing guarded wrapper with all required arguments and
streams progress. Omit `--confirm` to validate without deployment. Plans expire
after 30 minutes; changed plans require fresh confirmation. Neither helper
authorizes arbitrary recipes, bypasses policy, or reads HF Secret data.

## Auto-heal escalation policy

`notifications.escalationMinSeverity` defaults to `high`: High and Critical
unresolved incidents reach configured external sinks; Low and Medium remain in
the stdout audit. Human email, Slack and Markdown summaries omit raw incident
JSON. Existing action-catalog, namespace, risk-tier and approval gates remain.
The recovery episode budget defaults to three attempts, with fresh observation
and verification; only eligible Deployment pod restarts are repeatable. LLM
suggestions are not executed as arbitrary shell commands.

`notifications.healedDelivery` defaults to `immediate` for this standalone chart.
An integrating chart may opt into `digest` only when it supplies a durable memory
reader and a working infrastructure report delivery path. In digest mode,
successful-heal external messages are suppressed; the audit remains available
for that report. An unconfigured digest consumer would hide success notifications.

## Third-Party Dependencies

See this recipe's [third-party notices](THIRD-PARTY-NOTICES), the deployer's
[third-party notices](../../../tools/kubernetes-deployer/THIRD-PARTY-NOTICES),
and the repository [third-party notices](../../../../THIRD-PARTY-NOTICES) for
upstream licenses, versions, immutable artifacts, and local modifications.

## Optional OpenClaw and Slack

See the [OpenShift validation results](docs/openclaw-validation.md) for tested
runtime, tool execution, workspace retention, Slack delivery, and current limits.

See [runtime selection and Slack onboarding](docs/slack-openclaw.md). Hermes remains the default; native Slack chat and outgoing alerts are independent opt-ins. Slack chat defaults to a GET-only proxy and read-only Kubernetes RBAC. The explicit
`values-slack-remediation.example.yaml` overlay enables requested changes through
the acknowledged no-delete API path and daily infrastructure/Hugging Face Slack
reports. See the linked guide for the boundaries, RCA workflow, and delivery checks.


The optional `values-slack-remediation.example.yaml` overlay enables protected
advanced interactive access and the model-deploy skill. Authorized Slack users
can request application workload changes and named deletions; core namespaces,
cluster-scoped mutations/CRDs, Secret data, credential/RBAC operations, and PVC
deletion remain blocked. See [Slack workflow and boundaries](docs/slack-openclaw.md#hugging-face-report-thread-to-deployment).
Model plans still require approval after preflight. Autonomous autoheal has its
own policy and remains observe/dry-run in this overlay.
