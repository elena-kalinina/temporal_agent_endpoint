"""
[Tool(name='start-sms-verification', title=None, description='Start new phone number verification requests. If the request is successful, you should ask the user to enter the OTP they received on the phone number we are verifying.',
inputSchema={'type': 'object', 'properties': {'phoneNumber': {'type': 'string', 'description': 'Phone number in E.164 format to send the SMS to'}}, 'required': ['phoneNumber'],
'additionalProperties': False, '$schema': 'http://json-schema.org/draft-07/schema#'}, outputSchema=None, annotations=None, meta=None), Tool(name='report-sms-verification',
title=None, description='Report the received verification code to verify it, using the phone number of the user', inputSchema={'type': 'object', 'properties':
{'phoneNumber': {'type': 'string', 'description': 'Phone number in E.164 format used to start the verification process'}, 'oneTimePassword': {'type': 'string', 'description':
'The code which was received by the user submitting the SMS verification.'}}, 'required': ['phoneNumber', 'oneTimePassword'], 'additionalProperties': False, '$schema': 'http://json-schema.org/draft-07/schema#'}, o
utputSchema=None, annotations=None, meta=None), Tool(name='number-lookup', title=None, description='With quick and easy access to Number Lookup, you can enhance your communications and keep your database as clean
 as a whistle. Number Lookup checks against first-party numbering sources and provides real-time feedback. Improve communication by validating and verifying numbers, boosting delivery conversion rates,
 and saving money on marketing campaigns. Test numbers to ensure your recipients are ready and waiting to receive your messages!', inputSchema={'type': 'object', 'properties': {'phoneNumber':
 {'type': 'string', 'description': 'Phone number in E.164 format to look up'}}, 'required': ['phoneNumber'], 'additionalProperties': False, '$schema': 'http://json-schema.org/draft-07/schema#'},
 outputSchema=None, annotations=None, meta=None), ...

"""

import json  # Used for deep copying to avoid modifying original objects


def sanitize_schema_for_openai(schema: dict) -> dict:
    """
    Recursively traverses a JSON schema and rewrites 'anyOf' constructs
    containing simple enums into a single 'enum' list compatible with OpenAI.

    Args:
        schema: The JSON schema dictionary to sanitize.

    Returns:
        A new, sanitized JSON schema dictionary.
    """
    # Work on a copy to avoid modifying the original schema in place
    sanitized = json.loads(json.dumps(schema))

    # If the current part of the schema is not a dictionary, we can't process it.
    if not isinstance(sanitized, dict):
        return sanitized

    # --- The Core Logic: Find and Replace 'anyOf' ---
    if 'anyOf' in sanitized:
        # Check if this 'anyOf' matches the specific pattern we want to fix:
        # A list of dictionaries, where each dict has a 'type' of 'string' and an 'enum'.
        is_simple_enum_union = True
        all_enum_choices = []

        for sub_schema in sanitized['anyOf']:
            if (isinstance(sub_schema, dict) and
                    sub_schema.get('type') == 'string' and
                    'enum' in sub_schema and
                    isinstance(sub_schema['enum'], list)):
                all_enum_choices.extend(sub_schema['enum'])
            else:
                # This 'anyOf' is more complex than a simple union of enums.
                # We won't touch it to avoid breaking a valid complex schema.
                is_simple_enum_union = False
                break

        # If it matches our pattern, perform the rewrite!
        if is_simple_enum_union and all_enum_choices:
            # Add the 'type' and 'enum' keys to the current level
            sanitized['type'] = 'string'
            sanitized['enum'] = sorted(list(set(all_enum_choices)))  # Remove duplicates and sort
            # Delete the original 'anyOf' key
            del sanitized['anyOf']
            # We are done with this part of the schema, no need to recurse further down this branch
            return sanitized

    # --- Recursion Step: Traverse deeper into the schema ---
    # If we didn't rewrite an 'anyOf', we need to check nested properties.
    if 'properties' in sanitized and isinstance(sanitized['properties'], dict):
        for key, value in sanitized['properties'].items():
            sanitized['properties'][key] = sanitize_schema_for_openai(value)

    # Also check for schemas inside 'items' (for arrays)
    if 'items' in sanitized and isinstance(sanitized['items'], dict):
        sanitized['items'] = sanitize_schema_for_openai(sanitized['items'])

    return sanitized


def convert_tools_to_openai_functions(tool_definitions: list) -> list:
    """
    Takes a list of tool definitions, sanitizes their input schemas to be
    OpenAI-compatible, and then formats them into the OpenAI function list.

    Args:
        tool_definitions: A list of dictionaries, where each dict represents a tool
                          with 'name', 'description', and 'inputSchema'.

    Returns:
        A list of OpenAI-compatible function dictionaries.
    """
    openai_functions = []
    for tool_def in tool_definitions:
        # First, sanitize the input schema to handle the 'anyOf' issue
        sanitized_input_schema = sanitize_schema_for_openai(tool_def['inputSchema'])

        # Now, create the OpenAI function definition using the sanitized schema
        function = {
            "name": tool_def['name'],
            "description": tool_def['description'],
            "parameters": sanitized_input_schema
        }
        openai_functions.append(function)

    return openai_functions

# --- Your original tool definitions ---
# (I've created a problematic 'send-message' tool for this example)
tool_definitions = [
    {
        'name': 'start-sms-verification',
        'description': 'Start new phone number verification requests.',
        'inputSchema': {
            'type': 'object',
            'properties': {'phoneNumber': {'type': 'string', 'description': 'Phone number in E.164 format'}},
            'required': ['phoneNumber']
        }
    },
    {
        'name': 'send-message',
        'description': 'Sends a message over a specified channel.',
        'inputSchema': {
            'type': 'object',
            'properties': {
                'channel': {
                    'title': 'Channel',
                    'description': 'The channel to send the message on.',
                    # --- The problematic part ---
                    'anyOf': [
                        {'type': 'string', 'enum': ['sms']},
                        {'type': 'string', 'enum': ['whatsapp']},
                        {'type': 'string', 'enum': ['viber_service_msg']}
                    ]
                },
                'recipient': {'type': 'string', 'description': 'The recipient\'s identifier.'}
            },
            'required': ['channel', 'recipient']
        }
    }
]


# --- Use the conversion function ---
openai_compatible_tools = convert_tools_to_openai_functions(tool_definitions)


# --- Print the result to see the transformation ---
import pprint

print("--- Original Tool Schema for 'send-message' ---")
pprint.pprint(tool_definitions[1]['inputSchema'])

print("\n\n--- OpenAI-Compatible Tool Schema for 'send-message' ---")
# Find the transformed tool to print its parameters
transformed_tool = next(t for t in openai_compatible_tools if t["name"] == "send-message")
pprint.pprint(transformed_tool['parameters'])