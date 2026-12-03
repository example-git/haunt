"""Publish the native images exercised by the Nexus release workflow."""
import json
import os
from pathlib import Path
import subprocess


IMAGE = "ghcr.io/example-git/haunt-sync"
ARCHES = ("amd64", "arm64")


def output(*args):
    return subprocess.check_output(args, text=True).strip()


def manifest(ref, *, optional=False):
    p = subprocess.run(["docker", "buildx", "imagetools", "inspect", "--raw", ref],
                       text=True, capture_output=True)
    if p.returncode:
        if optional and any(s in p.stderr.lower() for s in ("not found", "manifest unknown")):
            return None
        raise RuntimeError(p.stderr)
    return json.loads(p.stdout)


def main():
    number = int(os.environ["GITHUB_RUN_NUMBER"])
    version = f"sync-{number}"
    release = f"{IMAGE}:{version}"
    alias = f"{IMAGE}:sync-latest"
    labels = {"org.opencontainers.image.version": version,
              "org.opencontainers.image.source": "https://github.com/example-git/haunt-sync",
              "vg.xo.haunt.hub-revision": os.environ["GITHUB_SHA"]}
    for path, label in (("sync", "org.opencontainers.image.revision"), ("client", "vg.xo.haunt.client-revision")):
        labels[label] = output("git", "rev-parse", f"HEAD:{path}")

    expected = {}
    for arch in ARCHES:
        name = f"haunt-sync-linux-{arch}"
        directory = Path("release/images") / name
        subprocess.run(["sha256sum", "--check", "--strict", "SHA256SUMS"], cwd=directory, check=True)
        output("docker", "load", "--input", directory / (name + ".docker.tar.gz"))
        info = json.loads(output("docker", "image", "inspect", "haunt-sync:check"))[0]
        if (info["Os"], info["Architecture"]) != ("linux", arch) or not labels.items() <= info["Config"]["Labels"].items():
            raise ValueError(f"Unexpected source or platform in {name}")
        tag = f"{release}-{arch}-{os.environ['GITHUB_RUN_ATTEMPT']}"
        output("docker", "tag", info["Id"], tag)
        output("docker", "push", tag)
        # Resolve the pushed digest, then verify its config is the tested image.
        digests = json.loads(output("docker", "image", "inspect", tag))[0]["RepoDigests"]
        ref = next(d for d in digests if d.startswith(IMAGE + "@"))
        if manifest(ref)["config"]["digest"] != info["Id"]:
            raise ValueError(f"Registry image differs from the tested {arch} image")
        expected[arch] = ref.split("@")[1]

    index = manifest(release, optional=True)
    if index is None:
        output("docker", "buildx", "imagetools", "create", "--tag", release,
               *(IMAGE + "@" + d for d in expected.values()))
        index = manifest(release)
    actual = [(d["platform"]["os"], d["platform"]["architecture"], d["digest"]) for d in index["manifests"]]
    if sorted(actual) != sorted(("linux", arch, digest) for arch, digest in expected.items()):
        raise ValueError("Published release manifest differs from verified images")
    previous = manifest(alias, optional=True)
    if previous:
        arch = next(d for d in previous["manifests"] if d["platform"]["architecture"] == "amd64")
        config = json.loads(output("docker", "buildx", "imagetools", "inspect", IMAGE + "@" + arch["digest"],
                                   "--format", "{{json .Image}}"))
        previous_version = config["config"]["Labels"]["org.opencontainers.image.version"]
        if int(previous_version.removeprefix("sync-")) > number:
            print(f"Verified {release}. A newer independent release already owns {alias}.")
            return
    output("docker", "buildx", "imagetools", "create", "--tag", alias, release)
    if manifest(alias) != index:
        raise ValueError("Independent channel differs from the verified release")
    print(f"Published {release} and {alias} for linux/amd64 and linux/arm64.")


if __name__ == "__main__":
    main()
