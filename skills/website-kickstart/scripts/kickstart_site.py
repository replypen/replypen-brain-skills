#!/usr/bin/env python3
"""Moved to replypen/replypen-skills skills/website-kickstart/scripts/kickstart_site.py: runs it there with ReplyPen's
fleet file (--fleet). Same arguments as before."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _forward import main  # noqa: E402

main("kickstart_site.py")
