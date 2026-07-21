#!/usr/bin/env python3
"""Entrypoint: load config, start the FastAPI app + camera supervisor.

Usage:
    python run.py                 # uses ./config.yaml and ./.env
    python run.py my_config.yaml
"""
from __future__ import annotations

import sys
from pathlib import Path

import uvicorn

from app.config import load_config
from app.logging_setup import setup_logging


def main() -> None:
    setup_logging()
    config_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent / "config.yaml"
    if not config_path.exists():
        raise SystemExit(f"config not found: {config_path} (copy config.example.yaml)")

    from app.autotune import autotune, ensure_first_run_prompt
    ensure_first_run_prompt(config_path)  # ask once (interactive only): co-located? tier?
    config = load_config(config_path)
    config._config_path = str(config_path)  # so a hardware-setting change can persist itself
                                             # to disk before restarting (see supervisor.py)
    autotune(config)  # detect CPU/RAM/GPU + co-location, tune recognition before it starts

    from app.onnx_threads import configure_onnx_threads
    configure_onnx_threads(config.recognition.intra_threads, config.recognition.inter_threads)

    # import here so config is available to the app factory
    from app.api import create_app

    app = create_app(config)
    uvicorn.run(app, host=config.server.host, port=config.server.port, log_level="warning")


if __name__ == "__main__":
    main()
