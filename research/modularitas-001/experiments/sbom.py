"""Build a minimal CycloneDX inventory from measured Python package evidence."""
import json
from pathlib import Path


def make(result):
    used = result["installed_record"]
    core = "pkg:pypi/ai-coordinator@" + used["ai-coordinator"]["version"]
    dependencies = {name:"pkg:pypi/" + name + "@" + values["version"]
                    for name,values in used.items() if name != "ai-coordinator"}
    components = []
    for name, ref in dependencies.items():
        component = {"type":"library","bom-ref":ref,"purl":ref,
                     "name":name,"version":used[name]["version"]}
        wheels = [wheel for f,wheel in result["dependency_entries"].items() if f.startswith(name + "-")]
        if wheels:
            component["hashes"] = [{"alg":"SHA-256","content":wheels[0]["sha256"]}]
            component["properties"] = [{"name":"modularitas:artifact_origin",
                                        "value":result["dependencies_origin"]}]
        components.append(component)

    root = {"type":"application","bom-ref":core,"purl":core,"name":"ai-coordinator",
            "version":used["ai-coordinator"]["version"],
            "hashes":[{"alg":"SHA-256","content":result["alpha_wheel_sha256"]}]}
    return {"bomFormat":"CycloneDX","specVersion":"1.6","version":1,
            "metadata":{"component":root,
                        "properties":[{"name":"modularitas:scope","value":"Linux laboratory minimal install"}]},
            "components":components,
            "dependencies":[{"ref":core,"dependsOn":[dependencies["cryptography"]]},
                            {"ref":dependencies["cryptography"],"dependsOn":[dependencies["cffi"]]},
                            {"ref":dependencies["cffi"],"dependsOn":[dependencies["pycparser"]]},
                            {"ref":dependencies["pycparser"],"dependsOn":[]}]}


if __name__ == "__main__":
    data = Path(__file__).resolve().parent.parent / "data" / "package.json"
    print(json.dumps(make(json.loads(data.read_bytes())),indent=2))
