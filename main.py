"""MathPrinter 启动入口。"""

from __future__ import annotations

import sys


def _self_test() -> int:
    """无界面自检，供打包后的 .app 验证核心模块是否完整。"""
    import math

    from mathprinter import __version__, coords, intersections, parser, plotter, update
    from mathprinter.model import PlotSpec

    def curve(text: str) -> plotter.PlotCurve:
        expr = parser.parse_expression(text, "x")
        return plotter.PlotCurve(
            label=text,
            color="#0071E3",
            fn=parser.build_function(expr, "x"),
        )

    spec = PlotSpec(xmin=-10.0, xmax=10.0, samples=500)
    result = intersections.find_intersections([curve("x"), curve("x^2")], spec)
    points = sorted((round(point.x, 6), round(point.y, 6)) for point in result.points)
    if points != [(0.0, 0.0), (1.0, 1.0)]:
        print(f"self-test failed: {points}", file=sys.stderr)
        return 1
    exact, decimal = intersections.format_point(0.7853981633974483, 0.7071067811865476)
    if exact != "(π/4, √2/2)" or decimal != "(0.785398, 0.707107)":
        print(f"self-test failed: {exact!r} {decimal!r}", file=sys.stderr)
        return 1
    query = coords.find_points([curve("sin(x)")], spec, "x", math.pi / 2)
    if query.total != 1 or abs(query.points[0].y - 1.0) > 1e-6:
        print(f"self-test failed: coordinate query {query.points}", file=sys.stderr)
        return 1
    large_exact, _ = intersections.format_value(19 * math.pi / 6)
    if large_exact is not None:
        print(f"self-test failed: large pi multiple {large_exact!r}", file=sys.stderr)
        return 1
    if not update.is_newer("v1.5.0", "1.4.9"):
        print("self-test failed: version comparison", file=sys.stderr)
        return 1
    digest = "c2c156d8d1d1c9236ce600375c6c10cf9232fbad2a417baa77381be914980b85"
    if update.sha256_from_text(f"SHA-256: {digest}") != digest:
        print("self-test failed: update digest parser", file=sys.stderr)
        return 1
    print(f"MathPrinter {__version__} self-test ok")
    return 0


def main() -> None:
    if "--version" in sys.argv:
        from mathprinter import __version__

        print(f"MathPrinter {__version__}")
        return
    if "--self-test" in sys.argv:
        raise SystemExit(_self_test())
    if "--check-update" in sys.argv:
        from mathprinter import __version__, update

        try:
            release = update.fetch_latest_release()
        except update.UpdateError as exc:
            print(f"check-update failed: {exc}", file=sys.stderr)
            raise SystemExit(1) from exc
        newer = update.is_newer(release.version, __version__)
        print(
            f"current={__version__} latest={release.version} newer={str(newer).lower()} "
            f"asset={release.dmg_name} sha256={release.sha256 or '-'}"
        )
        print(
            f"frozen={getattr(sys, 'frozen', False)!r} "
            f"auto_check={update.auto_check_enabled()} "
            f"settings={update.settings_path()}"
        )
        return

    from mathprinter.app import main as run

    run()


if __name__ == "__main__":
    main()
