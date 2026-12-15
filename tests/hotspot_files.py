"""Readers for the playbook and the configuration files it deploys."""
import configparser
import pathlib
import re
import shlex

import yaml

REPOSITORY = pathlib.Path(__file__).resolve().parent.parent
FILES = REPOSITORY / "files"

NGINX_REDIRECT = re.compile(r"location\s+(\S+)\s*\{\s*return\s+(\d{3})\s+(\S+);\s*\}")


def read_play():
    """The only play in playbook.yml."""
    (play,) = yaml.safe_load((REPOSITORY / "playbook.yml").read_text())
    return play


def copied_sources(play):
    """Repository paths of the files the playbook copies to the Pi."""
    return [task["copy"]["src"] for task in play["tasks"] if "copy" in task and not task["copy"].get("remote_src")]


def task_named(play, name):
    return next(task for task in play["tasks"] if task["name"] == name)


def read_settings(name):
    """The key=value lines of a hostapd or dnsmasq file; every key maps to the list of its values."""
    settings = {}
    for line in (FILES / name).read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            key, _, value = line.partition("=")
            settings.setdefault(key, []).append(value)
    return settings


def read_ini(name):
    """A systemd or NetworkManager file, with the case of its keys kept."""
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    parser.read_string((FILES / name).read_text())
    return parser


def read_nginx_redirects():
    """Location -> (status, target) of every redirect in the captive portal site."""
    text = (FILES / "captive-portal.nginx").read_text()
    return {location: (int(status), target) for location, status, target in NGINX_REDIRECT.findall(text)}


def kiwix_serve_arguments():
    """The options kiwix-serve starts with, e.g. {'--port': '8080'}."""
    words = shlex.split(read_ini("kiwix.service")["Service"]["ExecStart"])[1:]
    return dict(zip(words[::2], words[1::2]))
