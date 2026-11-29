"""Command line: python -m pipeline <new-release|check|fetch|run> ..."""
import argparse
import sys

from pipeline import acquire, manifest, run, sources
from pipeline.catalogue import CatalogueError, SignatureError
from pipeline.config import ROOT, all_targets, load_settings
from pipeline.documents import DocumentError
from pipeline.extractors.common import ExtractionError
from pipeline.policy import build as policy_build
from pipeline.policy.ceilings import PolicyError
from pipeline.tables.launch import TableError

NO_LIVE_TILES_HELP = ("block OneMap in the smoke test and skip its live-tile checks, so nothing "
                      "contacts OneMap (CI, user 2026-11-27)")


def cmd_new_release(args, root):
    try:
        created = sources.new_release(root, args.release)
    except (ValueError, FileExistsError) as e:
        print(f"ERROR: {e}")
        return 1
    for path in created:
        print(f"  created {path.relative_to(root).as_posix()}")
    return 0


def cmd_check(args, root):
    settings = load_settings(root)
    targets = all_targets(root) if args.target == "all" else [args.target]
    failed = False
    for target in targets:
        try:
            problems = sources.check(root, target, settings)
        except ValueError as e:
            problems = [str(e)]
        print(f"check {target}: " + ("OK" if not problems else f"{len(problems)} problem(s)"))
        for p in problems:
            print(f"  {p}")
        failed |= bool(problems)
    return 1 if failed else 0


def cmd_fetch(args, root):
    try:
        report = acquire.fetch(root, args.target, refetch=args.refetch, reason=args.reason)
    except (ValueError, manifest.ManifestError) as e:
        print(f"ERROR: {e}")
        return 1
    print("\n".join(report.lines()))
    return 1 if report.failed else 0


def cmd_run(args, root):
    try:
        return run.run(root, args.release)
    except (run.RunError, CatalogueError, SignatureError, DocumentError, ExtractionError,
            TableError) as e:
        print(f"ERROR ({type(e).__name__}): {e}")
        return 1


def cmd_policy(args, root):
    try:
        return policy_build.run(root)
    except (CatalogueError, SignatureError, DocumentError, PolicyError,
            manifest.ManifestError) as e:
        print(f"ERROR ({type(e).__name__}): {e}")
        return 1


def cmd_locate(args, root):
    from pipeline.clients.osm import OSMError
    from pipeline.derived import site_location
    try:
        return site_location.locate(root, args.release, refetch=args.refetch)
    except (site_location.LocateError, OSMError, manifest.ManifestError) as e:
        print(f"ERROR ({type(e).__name__}): {e}")
        return 1


def cmd_walk_network(args, root):
    from pipeline.clients.osm import OSMError
    from pipeline.derived import walk_network
    try:
        walk_network.fetch(root, args.release, refetch=args.refetch, reason=args.reason)
    except (walk_network.WalkError, OSMError, manifest.ManifestError) as e:
        print(f"ERROR ({type(e).__name__}): {e}")
        return 1
    return 0


def cmd_walk_barriers(args, root):
    from pipeline.clients.osm import OSMError
    from pipeline.derived import walk_barriers, walk_network
    try:
        walk_barriers.fetch(root, args.release, refetch=args.refetch, reason=args.reason)
    except (walk_network.WalkError, OSMError, manifest.ManifestError) as e:
        print(f"ERROR ({type(e).__name__}): {e}")
        return 1
    return 0


def cmd_compare_poc(args, root):
    from pipeline.derived import compare
    return 1 if compare.poc_report(root, args.release) else 0


def cmd_smoke(args, root):
    from pipeline import smoke_test
    if args.base_url:
        if not smoke_test.wait_for_deploy(root, args.base_url, timeout=args.wait):
            return 1
    return smoke_test.run(root, live_tiles=not args.no_live_tiles, base_url=args.base_url)


def cmd_freeze(args, root):
    from pipeline import freeze
    try:
        return freeze.freeze(root, args.release)
    except freeze.FreezeError as e:
        print(f"ERROR: {e}")
        return 1


def cmd_build_site(args, root):
    from pipeline import build_site
    try:
        return build_site.build(root, smoke=not args.no_smoke, publish=args.publish,
                                live_tiles=not args.no_live_tiles)
    except (build_site.BuildError, CatalogueError) as e:
        print(f"ERROR ({type(e).__name__}): {e}")
        return 1


def cmd_check_map(args, root):
    from pipeline.derived import check_map
    try:
        check_map.build(root, args.release)
    except FileNotFoundError as e:
        print(f"ERROR: {e} (run locate first)")
        return 1
    return 0


def main(argv=None, root=ROOT):
    # Rate pages print '▪', which a cp1252 Windows console can't show: escape, don't crash.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="python -m pipeline")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("new-release", help="create a release's config and raw folders")
    p.add_argument("release", help="YYYY-MM")
    p.set_defaults(func=cmd_new_release)
    p = sub.add_parser("check", help="validate sources.csv and status.csv")
    p.add_argument("target", help="YYYY-MM, policy, datasets, reference or all")
    p.set_defaults(func=cmd_check)
    p = sub.add_parser("fetch", help="snapshot every source row with a URL")
    p.add_argument("target", help="YYYY-MM, policy, datasets or reference")
    p.add_argument("--refetch", metavar="NAME",
                   help="download only this row, once, whatever its repeat setting")
    p.add_argument("--reason", default="", help="why, recorded in the manifest notes")
    p.set_defaults(func=cmd_fetch)
    p = sub.add_parser("run", help="extract, check and build a release's launch tables")
    p.add_argument("release", help="YYYY-MM")
    p.set_defaults(func=cmd_run)
    p = sub.add_parser("policy", help="build the policy tables, registry and mapping check "
                       "(exit 2: complete so far, inputs still pending)")
    p.set_defaults(func=cmd_policy)
    p = sub.add_parser("locate", help="propose site points and OSM outlines, and check them")
    p.add_argument("release", help="YYYY-MM")
    p.add_argument("--refetch", action="store_true",
                   help="take a new OSM snapshot even if one with the same query exists")
    p.set_defaults(func=cmd_locate)
    p = sub.add_parser("walk-network", help="take the release's OSM walking-network snapshot "
                       "(one Overpass query) for the walks to MRT")
    p.add_argument("release", help="YYYY-MM")
    p.add_argument("--refetch", action="store_true",
                   help="take a new snapshot even if one with the same query exists")
    p.add_argument("--reason", default="",
                   help="why a new snapshot supersedes the release's earlier one (required then)")
    p.set_defaults(func=cmd_walk_network)
    p = sub.add_parser("walk-barriers", help="take the release's OSM snapshot of expressways "
                       "and water (one Overpass query) for the walk crossing check")
    p.add_argument("release", help="YYYY-MM")
    p.add_argument("--refetch", action="store_true",
                   help="take a new snapshot even if one with the same query exists")
    p.add_argument("--reason", default="",
                   help="why a new snapshot supersedes the release's earlier one (required then)")
    p.set_defaults(func=cmd_walk_barriers)
    p = sub.add_parser("check-map", help="write data/interim/<release>/check_map.html")
    p.add_argument("release", help="YYYY-MM")
    p.set_defaults(func=cmd_check_map)
    p = sub.add_parser("compare-poc", help="2026-06 derived tables against the PoC, and resale "
                       "medians against HDB's printed comparables")
    p.add_argument("release", nargs="?", default="2026-06")
    p.set_defaults(func=cmd_compare_poc)
    p = sub.add_parser("freeze", help="freeze a closed release whose run exits 0 into "
                       "data/processed/frozen/<release>/")
    p.add_argument("release", help="YYYY-MM")
    p.set_defaults(func=cmd_freeze)
    p = sub.add_parser("build-site", help="write web/data/*.json for the toggle releases whose "
                       "run passed and whose required slots are filled, then run the browser "
                       "smoke test (exit 2: some skipped)")
    p.add_argument("--no-smoke", action="store_true",
                   help="skip the browser smoke test (python -m pipeline smoke runs it alone)")
    p.add_argument("--publish", action="store_true",
                   help="the build to publish: refuse (exit 1, nothing written) while any "
                   "panel_facts.csv row is not approved; without it they are only noted")
    p.add_argument("--no-live-tiles", action="store_true", help=NO_LIVE_TILES_HELP)
    p.set_defaults(func=cmd_build_site)
    p = sub.add_parser("smoke", help="browser smoke test of web/ (live-tile failures fail here; "
                       "inside build-site they are warnings)")
    p.add_argument("--no-live-tiles", action="store_true", help=NO_LIVE_TILES_HELP)
    p.add_argument("--base-url", metavar="URL",
                   help="test the deployed site at URL instead of serving web/ locally: first wait "
                   "until every file there equals the local web/ build, then run the checks "
                   "(post-deploy check, user 2026-11-29)")
    p.add_argument("--wait", type=int, default=600, metavar="SECONDS",
                   help="with --base-url, how long to wait for the deploy to match (default 600: "
                   "GitHub Pages serves with max-age=600)")
    p.set_defaults(func=cmd_smoke)
    args = parser.parse_args(argv)
    if args.command == "fetch" and args.reason and not args.refetch:
        parser.error("--reason needs --refetch")
    return args.func(args, root)
