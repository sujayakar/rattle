#!/usr/bin/env bash
# Copyright 2026 Anthropic PBC
# SPDX-License-Identifier: Apache-2.0

# Builds the kernel, boots it in QEMU with its serial port on the terminal, and exits with what its
# `main` returned, or 127 after a trap.
set -euo pipefail
cd "$(dirname "$0")/../.."

bazel build //examples/microkernel:image
status=0
qemu-system-x86_64 -cpu max -m 128M -display none -serial stdio -no-reboot \
    -device isa-debug-exit,iobase=0xf4,iosize=4 \
    -kernel bazel-bin/examples/microkernel/kernel.img "$@" || status=$?

# The device turns a byte into twice that plus one. Any even status is QEMU's own.
if (( status % 2 == 0 )); then
    echo "QEMU ended with status $status, and not by the kernel" >&2
    exit 1
fi
exit $(( status / 2 ))
