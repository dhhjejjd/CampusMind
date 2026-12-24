# CampusMind (知行校园) — Workspace Rules

## Project Overview
- Competition project: **CampusMind (知行校园)**, 20th National College Student Software Innovation Competition ("AI 融入日常" track).
- Stack: Vue 3 + Vite + Three.js (`ui/`) + Spring / Tomcat 10.1.34 + Portable H2 (`src/main/java`, `local_run.py`) + optional Python FastAPI AI service (`ai-service/`).
- Active Windows repo: `C:\Users\39494\Documents\Codex\2026-11-29\new-chat\work\campus` (NEVER edit or launch the old duplicate `work\campus-quality`).
- Local Blender binary: `D:\codex\3D-Tools\blender-5.3.1-windows-x64\blender.exe` (Blender 5.3.1).

## Launch & Build Workflow
- User's double-click entrypoints: `CampusMind-一键启动.cmd` (start) and `CampusMind-一键停止.cmd` (stop). Keep the root directory clean—do not add redundant launcher scripts.
- Startup chain: `CampusMind-一键启动.cmd` -> `start-campus.ps1` -> `start-demo.ps1` -> `local_run.py`.
- Fast UI iteration: `local_run.py` caches the unpacked WAR in `local-data/webapp-cache` and auto-syncs `src/main/webapp/ui-dist` and `src/main/webapp/assets/campus-world-v3.glb`. After editing `ui/src/*`, only `npm.cmd run build` is needed (skip slow `mvnw.cmd package` unless Java code changed or `target/ROOT.war` is missing).
- Fast boot invariants in `local_run.py`: keep `.schema.stamp` single-JVM H2 migration caching and `<JarScanFilter tldSkip="*.jar" />` in `conf/context.xml` (zero JSP taglibs are used; do NOT skip Spring `ServletContainerInitializer` JARs).

## Blind Review (匿名盲审) Hard Rules
- NEVER put real university, campus, mountain, or city names in `ui/src/GeoScene.ts` or other competition-facing UI/code files.
- Keep `blender-project/` and `.agents/` excluded from any blind-review submission bundle.

## Code Quality & Communication
- Before delivering edits to `ui/src/GeoScene.ts`, check: bracket balance, no TDZ (`const` called before declaration), `dispose()` cleans up all listeners/materials/tweens, and day/night lighting parity.
- **GitHub Auto-Sync (User Authorized)**: After every verified update, automatically stage relevant tracked changes, commit with a concise conventional commit message, and `git push origin main` (never commit secrets, `local-data/`, `*.blend1`, or temporary render dumps).
- Communicate in concise, direct Simplified Chinese with zero fluff.
- For current progress and immediate next tasks, read @.agents/HANDOFF.md.
