"""Check or update the existing Nova Lambda from a signed-in AWS CLI profile."""

import argparse
import base64
import hashlib
import io
import json
import re
import subprocess
from pathlib import Path
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parent
FUNCTION = "nova-ai-alexa"
REGION = "eu-west-1"


def aws(profile, operation, *arguments, payload=None):
    command = ["aws", "--profile", profile, "--region", REGION,
               "--no-cli-pager", "--no-cli-auto-prompt", "--output", "json",
               "lambda", *operation.split(), "--function-name", FUNCTION, *arguments]
    if payload is None:
        result = subprocess.run(command, capture_output=True, text=True, check=False)
    else:
        with NamedTemporaryFile(mode="w", encoding="utf-8") as config_file:
            json.dump(payload, config_file)
            config_file.flush()
            command.extend(("--cli-input-json", f"file://{config_file.name}"))
            result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode:
        message = f"AWS CLI operation {operation} failed (exit {result.returncode})."
        detail = re.search(r"An error occurred \(([A-Za-z0-9_]+)\)", result.stderr)
        if detail:
            message += f" AWS error: {detail[1]}."
        raise RuntimeError(message)
    return json.loads(result.stdout) if result.stdout.strip() else None


def archive():
    package = io.BytesIO()
    with ZipFile(package, "w") as bundle:
        info = ZipInfo("lambda_function.py")
        info.external_attr = 0o100644 << 16
        bundle.writestr(info, (ROOT / info.filename).read_bytes(), ZIP_DEFLATED)
    return package.getvalue()


def local_key():
    env_file = ROOT / ".env"
    if env_file.stat().st_mode & 0o077:
        raise RuntimeError("Restrict .env to your user with chmod 600 .env.")
    for line in env_file.read_text(encoding="utf-8-sig").splitlines():
        match = re.fullmatch(r"\s*(?:export\s+)?OPENAI_API_KEY\s*=\s*(['\"]?)(sk-[A-Za-z0-9_-]+)\1\s*", line)
        if match:
            return match[2]
    raise RuntimeError("Set OPENAI_API_KEY in .env before configuring Lambda.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", required=True, help="AWS CLI profile for the Nova account")
    parser.add_argument("--deploy", action="store_true", help="Update the function code")
    parser.add_argument("--configure-key", action="store_true", help="Set the key from .env")
    args = parser.parse_args()

    try:
        key = local_key() if args.configure_key else None
        package = archive()
        digest = base64.b64encode(hashlib.sha256(package).digest()).decode("ascii")
        config = aws(args.profile, "get-function-configuration")
        print(f"AWS target: {config['FunctionArn']}")
        if args.deploy and config["CodeSha256"] != digest:
            with TemporaryDirectory(prefix="nova-deploy-") as temp_dir:
                path = Path(temp_dir) / "nova-ai-alexa.zip"
                path.write_bytes(package)
                aws(args.profile, "update-function-code", "--zip-file", f"fileb://{path}",
                    "--revision-id", config["RevisionId"])
                aws(args.profile, "wait function-updated-v2")
            config = aws(args.profile, "get-function-configuration")
        if config["CodeSha256"] == digest:
            print("Local ZIP matches the deployed Lambda code.")
        elif args.deploy:
            raise RuntimeError("Lambda returned a different code hash after deployment.")
        else:
            print("Local ZIP differs from the deployed ZIP. Use --deploy to update it.")

        if key:
            environment = config.get("Environment", {})
            if environment.get("Error"):
                raise RuntimeError("AWS did not return environment variables. Update was skipped.")
            variables = dict(environment.get("Variables", {}))
            if variables.get("OPENAI_API_KEY") != key:
                variables["OPENAI_API_KEY"] = key
                aws(args.profile, "update-function-configuration", payload={
                    "RevisionId": config["RevisionId"], "Environment": {"Variables": variables},
                })
                aws(args.profile, "wait function-updated-v2")
            print("OPENAI_API_KEY is configured on the Lambda function.")
    except FileNotFoundError as error:
        if error.filename == "aws":
            parser.exit(1, "Install AWS CLI v2 and sign in with aws login first.\n")
        parser.exit(1, f"Required local file is missing: {error.filename}\n")
    except RuntimeError as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
