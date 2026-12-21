#!/usr/bin/env bash
# CI-only media prerequisites: keep Intel verification on published bottles.
set -euo pipefail

export HOMEBREW_NO_AUTO_UPDATE=1
export HOMEBREW_NO_INSTALL_UPGRADE=1
export HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK=1
brew untap aws/tap >/dev/null 2>&1 || true

if [[ "$(uname -m)" == "x86_64" ]]; then
    # Homebrew stopped publishing Intel bottles in September 2026. This
    # snapshot includes FFmpeg 9.0.1, VapourSynth 79 and their Intel bottles.
    # Pin the complete dependency graph, not just the three top-level formulae.
    core_revision=fbb6990e8a9d2d0409e14eb9d0c6d728ddf4b1ab
    core_path="$(brew --repository)/Library/Taps/homebrew/homebrew-core"
    if [[ ! -d "$core_path/.git" ]]; then
        git init "$core_path"
        git -C "$core_path" remote add origin https://github.com/Homebrew/homebrew-core.git
    fi
    git -C "$core_path" fetch --depth 1 https://github.com/Homebrew/homebrew-core.git "$core_revision"
    git -C "$core_path" checkout --detach FETCH_HEAD
    export HOMEBREW_NO_INSTALL_FROM_API=1
    # Keep subsequent installer calls on this same graph during this CI job.
    if [[ -n "${GITHUB_ENV:-}" ]]; then
        {
            echo "HOMEBREW_NO_INSTALL_FROM_API=1"
            echo "HOMEBREW_NO_AUTO_UPDATE=1"
            echo "HOMEBREW_NO_INSTALL_UPGRADE=1"
            echo "HOMEBREW_NO_INSTALLED_DEPENDENTS_CHECK=1"
        } >> "$GITHUB_ENV"
    fi
fi

# Fail promptly if a bottle is unavailable instead of starting source builds.
brew install --force-bottle ffmpeg vapoursynth ffms2
ffmpeg -version
vspipe --version
