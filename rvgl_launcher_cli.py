#!/usr/bin/env python3

import sys
import os
import argparse
import textwrap
import time

from rv_launcher.config import prepare_config, save_config
from rv_launcher.startup import prepare_folders, prepare_recipes
from rv_launcher.helpers import (
    launch_game, game_installed, print_log, open_folder, get_data_dir,
    get_save_dir,
)
from rv_launcher.logging import LogFile
from rv_launcher.packages import Repo
from rv_launcher.events import EventCatalog
from rv_launcher.recipes import Recipe
from rv_launcher.updates import install_update
from rv_launcher.network import IpcHelper
from rv_launcher.version import __version__
from rv_launcher import common
from rv_launcher.common import *


def init():
    common.log_file = LogFile()
    common.repo = Repo()
    common.event_catalog = EventCatalog()
    prepare_config()
    prepare_folders()
    prepare_recipes()


def do_status(args):
    common.repo.generate_package_info(fetch=True)
    print(f"RVGL Launcher v{__version__}")
    print(f"Platform: {PLATFORM}")
    print(f"Data dir: {get_data_dir()}")
    print(f"Config dir: {CONFIG_DIR}")
    print(f"Save dir: {get_save_dir()}")
    print(f"Installed: {'yes' if CONFIG['installed'] else 'no'}")
    print(f"Default recipe: {CONFIG['default-recipe']}")
    print(f"Launch params: {CONFIG['launch-params']}")
    print()

    recipe_slug = CONFIG["default-recipe"]
    recipe = common.recipes.get(recipe_slug)
    if recipe:
        print(f"Recipe '{recipe.title}': {'ready' if recipe.check() else 'packages missing'}")

    print()
    print("Recipes:")
    for slug, r in common.recipes.items():
        status = "OK" if r.check() else "needs update"
        print(f"  {slug:20s} {r.title:30s} [{status}]")


def do_list_recipes(args):
    width = max((len(r.title) for r in common.recipes.values()), default=0)
    for slug in sorted(common.recipes):
        r = common.recipes[slug]
        status = "OK" if r.check() else "needs update"
        s = " (install)" if getattr(r, "install", False) else ""
        print(f"  {slug:20s}  {r.title:{width}s}  [{status}]{s}")


def do_list_packages(args):
    common.repo.generate_package_info(fetch=not args.offline)
    if common.repo.package_info:
        width = max(len(p) for p in common.repo.package_info)
        for pkg in sorted(common.repo.package_info):
            info = common.repo.package_info[pkg]
            installed = common.repo.is_installed(pkg)
            outdated = common.repo.is_outdated(pkg) if installed else False
            local = info.get("local", False)
            ver = info.get("version", "")
            parts = []
            if local:
                parts.append("local")
            if installed:
                if outdated:
                    parts.append("outdated")
                else:
                    parts.append("installed")
            else:
                parts.append("not installed")
            tag = f"[{', '.join(parts)}]" if parts else ""
            print(f"  {pkg:{width}s}  {ver:12s}  {tag}")
    else:
        print("No packages available (offline).")


def do_list_events(args):
    common.event_catalog.download_events()
    if not common.event_catalog.events:
        print("No events available.")
        return

    for eid in sorted(common.event_catalog.events):
        ev = common.event_catalog.events[eid]
        print(f"  {eid}")
        print(f"    Title:    {ev['title']}")
        print(f"    Date:     {ev['date']}")
        print(f"    Source:   {ev['source']}")
        if ev["hosts"]:
            for name, ip in ev["hosts"].items():
                print(f"    Host:     {name} ({ip})")
        if ev["packages"]:
            print(f"    Packages: {', '.join(ev['packages'])}")
        print()


def do_list_repos(args):
    common.repo.generate_package_info(fetch=not args.offline)
    if common.repo.repo_info:
        for url in sorted(common.repo.repo_info):
            info = common.repo.repo_info[url]
            disabled = info.get("disabled", False)
            local = info.get("local", False)
            tag = " (local)" if local else ""
            tag += " (disabled)" if disabled else ""
            print(f"  {info['name']:30s}  {info['status']:8s}  {url}{tag}")
    else:
        print("No repositories configured.")


def do_install(args):
    common.repo.generate_package_info(fetch=True)
    recipe_slug = args.recipe
    if recipe_slug not in common.recipes:
        print(f"Recipe '{recipe_slug}' not found.")
        return

    recipe = common.recipes[recipe_slug]
    print(f"Installing recipe '{recipe.title}'...")

    for progress in recipe.prepare():
        if progress is None:
            continue
        package, percent = progress
        print(f"  {package}: {percent}%", end="\r")
        sys.stdout.flush()

    print()
    if recipe.check():
        recipe.export_packlist()
        common.recipes["default"].packages = recipe.packages.copy()
        common.recipes["default"].root = recipe.root
        common.recipes["default"].writable = recipe.writable
        common.recipes["default"].save()
        common.recipes["default"].export_packlist()
        CONFIG["default-recipe"] = recipe_slug
        CONFIG["installed"] = True
        save_config()
        print("Installation complete.")
    else:
        print("Installation incomplete (some packages may have failed).")


def do_launch(args):
    common.repo.generate_package_info(fetch=True)
    recipe_slug = args.recipe or CONFIG["default-recipe"]
    if recipe_slug not in common.recipes:
        print(f"Recipe '{recipe_slug}' not found.")
        return

    recipe = common.recipes[recipe_slug]
    extra_args = args.args or []

    if args.join:
        extra_args.extend(["-lobby", args.join])

    if not recipe.check():
        print(f"Recipe '{recipe.title}' is not ready. Install it first.")
        return

    print(f"Launching game with recipe '{recipe.title}'...")
    recipe.export_packlist()

    out, ret = launch_game(recipe=recipe_slug, args=extra_args)
    if ret:
        print(f"Game exited with code {ret}.")
        if out:
            print(out)
    else:
        print("Game launched successfully.")


def do_join(args):
    do_launch(argparse.Namespace(recipe=None, join=args.ip, args=None))


def do_add_repo(args):
    common.repo.generate_package_info(fetch=False)
    common.repo.add_local_repo(args.url)
    print(f"Repository added: {args.url}")


def do_remove_repo(args):
    common.repo.generate_package_info(fetch=False)
    repo_list = [u for u in common.repo.repo_info if common.repo.repo_info[u].get("local")]
    if args.url in repo_list:
        common.repo.remove_local_repos([args.url])
        print(f"Repository removed: {args.url}")
    else:
        print(f"Repository not found: {args.url}")


def do_enable_repo(args):
    common.repo.generate_package_info(fetch=False)
    common.repo.enable_repo(args.url, enable=True)
    print(f"Repository enabled: {args.url}")


def do_disable_repo(args):
    common.repo.generate_package_info(fetch=False)
    common.repo.enable_repo(args.url, enable=False)
    print(f"Repository disabled: {args.url}")


def do_update(args):
    print("Checking for updates...")
    for status in install_update():
        if status:
            print(f"  {status}")
            if status == "":
                break
    print("Update check complete.")


def do_update_packs(args):
    common.repo.generate_package_info(fetch=not args.offline)
    recipe_slug = args.recipe or CONFIG["default-recipe"]
    if recipe_slug not in common.recipes:
        print(f"Recipe '{recipe_slug}' not found.")
        return

    recipe = common.recipes[recipe_slug]
    if recipe.check():
        print("All packages are up to date.")
        return

    print(f"Updating recipe '{recipe.title}'...")
    for progress in recipe.prepare():
        if progress is None:
            continue
        package, percent = progress
        print(f"  {package}: {percent}%", end="\r")
        sys.stdout.flush()
    print()
    print("Update complete.")


def do_update_events(args):
    common.event_catalog.download_events()
    print(f"Fetched {len(common.event_catalog.events)} events.")


def do_install_local(args):
    path = args.path
    if not os.path.isfile(path):
        print(f"File not found: {path}")
        return

    print(f"Installing local content: {path}")
    for progress, result in common.repo.install_local(path):
        if progress is not None:
            _, percent = progress
            print(f"  {percent}%", end="\r")
            sys.stdout.flush()
            continue
        if isinstance(result, dict) and "response" in result:
            print("\nArchive structure not recognized. Install anyway? [y/N] ", end="")
            ans = input().strip().lower()
            result["response"] = ans == "y"
            if not result["response"]:
                print("Cancelled.")
                return
            continue
        if isinstance(result, tuple):
            _, success = result
            if success:
                print("\nLocal content installed.")
            else:
                print("\nFailed to install local content.")
            return


def do_show_config(args):
    for key, value in CONFIG.items():
        print(f"  {key:25s} = {value}")


def do_set_config(args):
    if args.key in CONFIG:
        old = CONFIG[args.key]
        CONFIG[args.key] = args.value
        save_config()
        print(f"  {args.key}: {old} -> {args.value}")
    else:
        print(f"Unknown config key: {args.key}")


def do_clean(args):
    common.repo.generate_package_info(fetch=True)
    recipe_slug = args.recipe or CONFIG["default-recipe"]
    if recipe_slug not in common.recipes:
        print(f"Recipe '{recipe_slug}' not found.")
        return

    recipe = common.recipes[recipe_slug]
    print(f"Cleaning packages for '{recipe.title}'...")
    recipe.clean()
    CONFIG["installed"] = False
    save_config()
    print("Done.")


def do_open_data(args):
    open_folder(get_data_dir())
    print(f"Opened: {get_data_dir()}")


def do_open_config(args):
    open_folder(CONFIG_DIR)
    print(f"Opened: {CONFIG_DIR}")


def main():
    parser = argparse.ArgumentParser(
        prog="rvgl-launcher-cli",
        description="CLI for the RVGL Launcher (no GUI dependencies)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=textwrap.dedent("""\
            Examples:
              rvgl-launcher-cli status
              rvgl-launcher-cli install online
              rvgl-launcher-cli launch
              rvgl-launcher-cli join 1.2.3.4
              rvgl-launcher-cli list-events
              rvgl-launcher-cli list-packages --offline
        """),
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")

    sub = parser.add_subparsers(dest="command", metavar="<command>")

    p_status = sub.add_parser("status", help="Show installation and recipe status")
    p_status.set_defaults(func=do_status)

    p_install = sub.add_parser("install", help="Install game with a recipe")
    p_install.add_argument("recipe", nargs="?", default="original", help="Recipe slug (default: original)")
    p_install.set_defaults(func=do_install)

    p_launch = sub.add_parser("launch", help="Launch the game")
    p_launch.add_argument("recipe", nargs="?", default=None, help="Recipe slug (default: configured default)")
    p_launch.add_argument("args", nargs=argparse.REMAINDER, help="Extra arguments passed to the game")
    p_launch.add_argument("--join", "-j", help="IP to join in multiplayer")
    p_launch.set_defaults(func=do_launch)

    p_join = sub.add_parser("join", help="Join a multiplayer lobby")
    p_join.add_argument("ip", help="Server IP address")
    p_join.set_defaults(func=do_join)

    p_install_local = sub.add_parser("install-local", help="Install local content archive")
    p_install_local.add_argument("path", help="Path to .zip or .7z archive")
    p_install_local.set_defaults(func=do_install_local)

    p_list_recipes = sub.add_parser("list-recipes", help="List available recipes")
    p_list_recipes.set_defaults(func=do_list_recipes)

    p_list_packages = sub.add_parser("list-packages", help="List available packages")
    p_list_packages.add_argument("--offline", "-o", action="store_true", help="Skip fetching from network")
    p_list_packages.set_defaults(func=do_list_packages)

    p_list_events = sub.add_parser("list-events", help="List upcoming online events")
    p_list_events.set_defaults(func=do_list_events)

    p_list_repos = sub.add_parser("list-repos", help="List configured repositories")
    p_list_repos.add_argument("--offline", "-o", action="store_true", help="Skip fetching from network")
    p_list_repos.set_defaults(func=do_list_repos)

    p_add_repo = sub.add_parser("add-repo", help="Add a custom repository")
    p_add_repo.add_argument("url", help="Repository URL")
    p_add_repo.set_defaults(func=do_add_repo)

    p_remove_repo = sub.add_parser("remove-repo", help="Remove a custom repository")
    p_remove_repo.add_argument("url", help="Repository URL")
    p_remove_repo.set_defaults(func=do_remove_repo)

    p_enable_repo = sub.add_parser("enable-repo", help="Enable a disabled custom repository")
    p_enable_repo.add_argument("url", help="Repository URL")
    p_enable_repo.set_defaults(func=do_enable_repo)

    p_disable_repo = sub.add_parser("disable-repo", help="Disable a custom repository")
    p_disable_repo.add_argument("url", help="Repository URL")
    p_disable_repo.set_defaults(func=do_disable_repo)

    p_update = sub.add_parser("update", help="Check for launcher updates")
    p_update.set_defaults(func=do_update)

    p_update_packs = sub.add_parser("update-packs", help="Update installed packages for a recipe")
    p_update_packs.add_argument("recipe", nargs="?", default=None, help="Recipe slug (default: configured default)")
    p_update_packs.add_argument("--offline", "-o", action="store_true", help="Skip fetching from network")
    p_update_packs.set_defaults(func=do_update_packs)

    p_update_events = sub.add_parser("update-events", help="Refresh event information")
    p_update_events.set_defaults(func=do_update_events)

    p_show_config = sub.add_parser("show-config", help="Show current configuration")
    p_show_config.set_defaults(func=do_show_config)

    p_set_config = sub.add_parser("set-config", help="Set a configuration value")
    p_set_config.add_argument("key", help="Configuration key")
    p_set_config.add_argument("value", help="Configuration value")
    p_set_config.set_defaults(func=do_set_config)

    p_clean = sub.add_parser("clean", help="Remove installed packages for a recipe")
    p_clean.add_argument("recipe", nargs="?", default=None, help="Recipe slug (default: configured default)")
    p_clean.set_defaults(func=do_clean)

    p_open_data = sub.add_parser("open-data", help="Open data folder in file manager")
    p_open_data.set_defaults(func=do_open_data)

    p_open_config = sub.add_parser("open-config", help="Open config folder in file manager")
    p_open_config.set_defaults(func=do_open_config)

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        return

    init()
    args.func(args)


if __name__ == "__main__":
    main()
