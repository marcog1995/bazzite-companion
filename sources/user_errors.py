"""Public validation errors contain only reviewed, user-facing text."""
import re


class UserError(ValueError):
    """Safe for both local and paired clients. Never include command output."""


# Existing endpoints also return presentation text from platform helpers.
LEGACY_MESSAGES = {
    'sync','select-audio-output','select-microphone','apply-display','select-display',
    'streaming-start','streaming-stop','streaming-layout','streaming-recover','streaming-keep-layout',
    'streaming-text','streaming-qam','aliases-update','profile-exchange','action-preview',
    'display-preview','display-audio-test','device-action',
}
PRIVATE = re.compile(r'https?://|/home/|/tmp/|traceback|password|bearer |token[=: ]|secret|[\w-]{40,}',re.I)


def remote_message(route,error):
    if isinstance(error,UserError) or route in LEGACY_MESSAGES and type(error) is ValueError:
        message = str(error).strip()
        if message and message.isprintable() and not PRIVATE.search(message):
            return message[:350]
    return {
        'action':'The action could not run. Check its availability in Manager.',
        'automation':'Check the selected event, conditions and actions in Manager.',
        'pc-status':'Refresh Currently Playing and check the active game.',
    }.get(route,'Manager rejected the request. Check the action, session and configuration.')
