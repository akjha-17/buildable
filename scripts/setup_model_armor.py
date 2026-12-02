"""Create or update the Model Armor templates the app screens with (D49). Safe to run again.

    python -m scripts.setup_model_armor

A template is a saved set of filters and how sure Model Armor must be before a
filter counts as matched. Code (app/security/model_armor.py) names the template on
every call and decides what a match means.

buildable-chat: the Brief screen's conversation.
  prompt injection and jailbreak   medium confidence and above
  responsible AI                   hate speech, harassment, sexually explicit, dangerous: medium and above
  sensitive data (basic)           card numbers, passwords, credentials and the like
Malicious URL detection is left off: asia-south1 does not list it while data residency is enforced.
"""

import sys

from google.api_core.exceptions import NotFound
from google.cloud import modelarmor_v1 as m
from google.protobuf.field_mask_pb2 import FieldMask

from app.security.model_armor import LOCATION, PROJECT, TEMPLATES, _client

MEDIUM = m.DetectionConfidenceLevel.MEDIUM_AND_ABOVE


def chat_template() -> m.Template:
    rai = [m.RaiFilterSettings.RaiFilter(filter_type=kind, confidence_level=MEDIUM)
           for kind in (m.RaiFilterType.HATE_SPEECH, m.RaiFilterType.HARASSMENT, m.RaiFilterType.SEXUALLY_EXPLICIT, m.RaiFilterType.DANGEROUS)]
    return m.Template(
        filter_config=m.FilterConfig(
            rai_settings=m.RaiFilterSettings(rai_filters=rai),
            pi_and_jailbreak_filter_settings=m.PiAndJailbreakFilterSettings(
                filter_enforcement=m.PiAndJailbreakFilterSettings.PiAndJailbreakFilterEnforcement.ENABLED, confidence_level=MEDIUM),
            sdp_settings=m.SdpFilterSettings(basic_config=m.SdpBasicConfig(filter_enforcement=m.SdpBasicConfig.SdpBasicConfigEnforcement.ENABLED)),
        ),
        template_metadata=m.Template.TemplateMetadata(
            # Off: Model Armor's screening log keeps the screened text itself, so a password someone pasted would land in
            # Cloud Logging. The API logs which filters matched, never the text (app/api/brief.py).
            log_sanitize_operations=False,
            log_template_operations=True,  # who changed a template, and when
            enforcement_type=m.Template.TemplateMetadata.EnforcementType.INSPECT_AND_BLOCK,
        ),
        labels={"app": "buildable", "use": "chat"},
    )


BUILDERS = {"chat": chat_template}


def ensure(use: str) -> None:
    client = _client()
    parent = f"projects/{PROJECT}/locations/{LOCATION}"
    name = f"{parent}/templates/{TEMPLATES[use]}"
    template = BUILDERS[use]()
    try:
        client.get_template(name=name)
    except NotFound:
        client.create_template(parent=parent, template_id=TEMPLATES[use], template=template)
        print(f"created {name}")
        return
    template.name = name
    client.update_template(template=template, update_mask=FieldMask(paths=["filter_config", "template_metadata", "labels"]))
    print(f"updated {name}")


if __name__ == "__main__":
    for use in sys.argv[1:] or BUILDERS:
        ensure(use)
