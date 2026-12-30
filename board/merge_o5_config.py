#!/usr/bin/env python3
"""把 o5_tools_snippet.json 合并进 /root/o5_config.json（幂等，按工具名覆盖）。

docs/03 的坑：/root/o5_config.json 存在时会完全取代默认配置，所以要先把
config.example.json 整份复制过来再改；改之前先在首页退出 Harness，否则退出时会写回旧设置。

用法（板上执行）：
  python3 merge_o5_config.py --app-dir /maixapp/modelbest/current/apps/map_omni_cam2 \
      --snippet /root/pineacam/o5_tools_snippet.json
"""
import argparse
import json
import os
import shutil
import time


def load(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def dump(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def merge_http(existing, incoming):
    by_name = {}
    for item in existing or []:
        if isinstance(item, dict) and item.get("name"):
            by_name[item["name"]] = item
    added, updated = [], []
    for item in incoming or []:
        name = item.get("name")
        if not name:
            continue
        if name in by_name:
            by_name[name] = item
            updated.append(name)
        else:
            by_name[name] = item
            added.append(name)
    return list(by_name.values()), added, updated


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--app-dir", default="/maixapp/modelbest/current/apps/map_omni_cam2")
    ap.add_argument("--config", default="/root/o5_config.json")
    ap.add_argument("--snippet", required=True)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--replace-http-tools", action="store_true",
                    help="仅保留片段中的 HTTP 工具，同名时最后一项生效")
    args = ap.parse_args()

    snippet = load(args.snippet)
    incoming = (snippet.get("tools", {}).get("custom", {}) or {}).get("http")
    if args.replace_http_tools and (not isinstance(incoming, list) or any(
            not isinstance(item, dict) or not isinstance(item.get("name"), str)
            or not item["name"].strip() for item in incoming)):
        ap.error("替换需要明确的 tools.custom.http 列表，且每项必须有名称")

    example = os.path.join(args.app_dir, "config.example.json")
    created = False
    if not os.path.exists(args.config):
        if not os.path.exists(example):
            raise SystemExit("找不到 %s，先确认 Harness 程序目录（docs/03）" % example)
        if args.dry_run:
            print("[dry-run] 会先 cp %s -> %s" % (example, args.config))
            cfg = load(example)
        else:
            shutil.copy2(example, args.config)
            created = True
            print("已从 config.example.json 复制出 %s" % args.config)
            cfg = load(args.config)
    else:
        cfg = load(args.config)

    tools = cfg.setdefault("tools", {})
    custom = tools.setdefault("custom", {})
    existing = custom.get("http")
    if args.replace_http_tools:
        existing_names = {item.get("name") for item in existing or [] if isinstance(item, dict)}
        merged, _, _ = merge_http([], incoming)
        added = [t["name"] for t in merged if t["name"] not in existing_names]
        updated = [t["name"] for t in merged if t["name"] in existing_names]
    else:
        merged, added, updated = merge_http(existing, incoming)
    custom["http"] = merged

    if args.dry_run:
        print("[dry-run] 新增 %s，覆盖 %s，最终 %d 个" % (added, updated, len(merged)))
        return

    if not created:
        stamp = time.strftime("%Y%m%d-%H%M%S")
        backup = "%s.bak-%s" % (args.config, stamp)
        shutil.copy2(args.config, backup)
        print("已备份到 %s" % backup)

    dump(args.config, cfg)
    print("写入 %s：新增 %s，覆盖 %s，共 %d 个 HTTP 工具" %
          (args.config, added or "无", updated or "无", len(merged)))
    print("改完重启 Harness 生效；启动日志会列出被跳过的工具。")


if __name__ == "__main__":
    main()
