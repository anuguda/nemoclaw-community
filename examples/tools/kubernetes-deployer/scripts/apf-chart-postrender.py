#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0
"""Helm post-renderer for mkhaas APF 0.2.2-driverconfig authenticated TLS.

Requires PyYAML. Copy Secret projections into owner-only regular files in tmpfs:
APF driverconfig.4 rejects symlinked trust files and group-readable private keys.
Run on every install/upgrade; rotate certificates by rolling the Deployment.
"""
import sys

import yaml


def adapt(documents):
    matched = 0
    for document in documents:
        if not document or document.get("kind") != "Deployment":
            continue
        pod = document["spec"]["template"]["spec"]
        gateway = next((c for c in pod.get("containers", [])
                        if c["name"] == "policy-gateway"), None)
        if gateway is None:
            continue
        if "--openshell-interceptor-allow-insecure-transport" in gateway.get("args", []):
            raise ValueError("Published APF qualification requires authenticated TLS")
        prepare = next(c for c in pod["initContainers"] if c["name"] == "prepare")
        volumes = {v["name"]: v for v in pod["volumes"]}
        if "interceptor-tls" not in volumes or "tls-runtime" in volumes:
            raise ValueError("Unexpected published APF chart volume contract")
        if prepare.get("command", [])[:2] != ["tar", "xzf"]:
            raise ValueError("Unexpected published APF chart prepare command")
        # Keep the original tar invocation as positional arguments, not shell text.
        original = prepare["command"]
        prepare["command"] = ["sh", "-ec",
            '"$@"; umask 077; cp /tls-src/tls.crt /tls-src/tls.key '
            '/tls-src/trust.toml /tls-runtime/; chmod 600 /tls-runtime/*',
            "prepare-tls", *original]
        prepare["volumeMounts"].extend([
            {"name": "interceptor-tls", "mountPath": "/tls-src", "readOnly": True},
            {"name": "tls-runtime", "mountPath": "/tls-runtime"},
        ])
        pod["volumes"].append({"name": "tls-runtime", "emptyDir": {"medium": "Memory"}})
        gateway["volumeMounts"] = [
            mount for mount in gateway["volumeMounts"] if mount["name"] != "interceptor-tls"
        ] + [{"name": "tls-runtime", "mountPath": "/etc/apf/interceptor-tls", "readOnly": True}]
        matched += 1
    if matched != 1:
        raise ValueError("Expected exactly one published APF Deployment")
    return documents


if __name__ == "__main__":
    try:
        documents = adapt(list(yaml.safe_load_all(sys.stdin)))
    except (ValueError, KeyError, StopIteration, yaml.YAMLError) as error:
        raise SystemExit(f"APF chart adaptation failed: {error}")
    yaml.safe_dump_all(documents, sys.stdout, sort_keys=False)
