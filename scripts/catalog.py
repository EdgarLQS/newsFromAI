"""Validate the entire public catalog before any network activity."""

import re
from urllib.parse import urlsplit

import yaml
from privacy import find_candidate_privacy_issues


class Unique(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep=deep)
        if len(result) != len(node.value):
            raise ValueError(
                f"sources.yaml 第 {node.start_mark.line + 1} 行附近有重复字段"
            )
        return result


def catalog(text):
    try:
        sources = yaml.load(text, Loader=Unique)
    except yaml.YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        raise ValueError(
            "sources.yaml 格式错误" + (f"，第 {mark.line + 1} 行" if mark else "")
        ) from None
    if not isinstance(sources, list):
        raise ValueError("sources.yaml 必须是来源列表")
    ids = set()
    urls = set()
    active = []
    for i, s in enumerate(sources, 1):
        prefix = f"sources.yaml 第 {i} 项"
        if not isinstance(s, dict) or set(s) - {
            "name",
            "id",
            "type",
            "url",
            "max_age_days",
            "enabled",
        }:
            raise ValueError(prefix + " 含未知字段")
        s = {"enabled": True, "type": "rss", "max_age_days": 2, **s}
        if not all(
            isinstance(s.get(k), str)
            and s[k].strip() == s[k]
            and s[k]
            and s[k].isprintable()
            for k in ("name", "id", "url")
        ):
            raise ValueError(prefix + " 需要有效 id、name、url")
        if not re.fullmatch("[a-zA-Z0-9_.-]{1,80}", s["id"]) or s["id"] in ids:
            raise ValueError(prefix + " 的 id 非法或重复")
        ids.add(s["id"])
        try:
            u = urlsplit(s["url"])
            if (
                u.scheme != "https"
                or not u.hostname
                or u.username is not None
                or u.port not in (None, 443)
                or u.fragment
                or re.search(r"[\s\\]", s["url"])
                or find_candidate_privacy_issues(s)
            ):
                raise ValueError()
        except ValueError:
            raise ValueError(
                prefix + " 请使用无凭证的 HTTPS 地址并检查隐私字段"
            ) from None
        if (
            type(s["enabled"]) is not bool
            or type(s["max_age_days"]) is not int
            or not 1 <= s["max_age_days"] <= 365
            or s["type"] not in ("rss", "web")
        ):
            raise ValueError(prefix + " 检查 enabled、type 或 max_age_days（1 到 365）")
        if s["enabled"]:
            if s["url"] in urls:
                raise ValueError(prefix + " 重复的订阅地址")
            urls.add(s["url"])
            active.append(s)
    if not active:
        raise ValueError("未启用任何来源")
    return active
