<!-- source: https://docs.vapi.ai/assistants/versioning/versioning-assistants.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Versioning with assistants

> Publish assistant changes, review version history, restore an earlier configuration as a new current version, and select the published assistant version for a call.

## How assistant versioning works

[Assistants](/assistants) follow the [versioning lifecycle](/assistants/versioning). Edit the draft, then publish it to create a version. Published versions do not change. To reuse an earlier configuration, restore it. Vapi immediately creates a new version from that configuration and makes it current.

The assistant list and header show the selected version. A draft appears separately when the assistant has unpublished changes.

![Jamie assistant with the Versions menu open and version v1 named First draft marked Current](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/00662e9a91c1e23d4d27b66d057650a02b6212d1169b3b5756bf5d50a6b610f2/static/images/versioning/assistant-version-menu.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094909Z&X-Amz-Expires=604800&X-Amz-Signature=18a8e545ad6ffc45e851482d155579b22628d5ac1327e389db024f79855e62d8&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

## Test draft changes in Chat

In the assistant editor, select the down arrow next to **Talk**, then select **Chat**.

![Assistant editor menu opened from the arrow next to Talk, with Chat as the first option](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/f3f8ba09e32817524568b3af4865ddebcf01ff7483c5b4327aa5e0e1ddc5c8c9/static/images/versioning/assistant-chat-menu.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094909Z&X-Amz-Expires=604800&X-Amz-Signature=11fb9f026f39810c4eb93b5a0a8e8c19e172f27d57612f769b70f8aece90b16f&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

Chat uses the unsaved configuration shown in the editor instead of the current published version, so you can test your changes before publishing.

## Publish a new version

Publishing turns your current draft into a new version and makes it the **current** version.

#### Edit your draft

Make changes to the assistant. Vapi saves your edits automatically as a draft. The changes do not affect live calls.

#### Review the changes

Select **Publish** to compare the draft with the current published version. In the diff, you can copy individual lines, wrap long lines, move between changes, or copy the complete diff.

![Publish Assistant dialog comparing Jamie's draft first message with the current published version](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/906eef6fac90a5373c7f6b42514eb0ffa091087b9aeeb4b90258af47a46e2045/static/images/versioning/assistant-publish-review.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094909Z&X-Amz-Expires=604800&X-Amz-Signature=6b8796340c66f0d7f1d3ca0f1c24c225df3745024fa32986c75b74d61be6faec&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Name and describe the version

Give the version a name. You can also add a short description so teammates understand what changed and why.

![Publish Assistant dialog with Clarify opening message entered as the version name and a description of the update](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/3cd64e0f8f7fa8273b76a4bf3e577dd92f3f34115c75015b5a2873f960b9fbc3/static/images/versioning/assistant-publish-details.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094909Z&X-Amz-Expires=604800&X-Amz-Signature=e87cbf103b83392a3cba5acbbe0eb29117dd45aa9d4398bb2e7ea9aa915f3be9&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Publish

Select **Publish** to create the version and make it current. To publish with the default settings, select **Quick Publish**. To remove the draft changes, select **Discard Changes…**.

## View version history

Open the version menu in the assistant header to see recent versions. Select **View Full History** to see all versions. The current published version is marked **Current**. Each version includes its version number, name, description, and publication time.

![Jamie assistant Version History panel showing Clarify opening message as the current v2 and First draft as v1](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/d73b2206fc53e001cf90c4c71f038ad3914fde9995e434b30ea517be4f93aaa7/static/images/versioning/assistant-version-history.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094909Z&X-Amz-Expires=604800&X-Amz-Signature=5e6dd25d896c8f7d49714aa4a19d86e642e23c5c40110f189cf0bb5029835058&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

From the version history, you can:

* Select **View changes** to compare a version with the previous version
* Select **Export** to download a version as JSON
* Select **Restore** to make an earlier configuration current as a new version

![Changes in v2 compared with v1 showing the updated firstMessage value](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/f1db9e403828f2612a1525c769a57544550f1a828fd0d1de24461eb5b69ddb95/static/images/versioning/assistant-version-diff.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094909Z&X-Amz-Expires=604800&X-Amz-Signature=d5c8ed7204ef9da7cbd8f96e4580c4a53832d1eacc66ff1168631e5fb278649e&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

## Restore a previous version

Open the version history and select **Restore** for an earlier version. Review the confirmation, then select **Restore version**. Vapi immediately creates a new version from the selected configuration and makes the new version current. For example, restoring v1 while v2 is current creates v3 with the v1 configuration.

![Restore version confirmation explaining that restoring v1 as the active version takes effect immediately](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/4d4fe99c5d7a48a15c70e17f6afea6f32e8da495add407f94c79b4dc58dd8cd6/static/images/versioning/assistant-restore-confirmation.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094909Z&X-Amz-Expires=604800&X-Amz-Signature=8cea777c77af0c7287c1310fd4eb271a5b42a9482e1c63600de15932e4c86bc3&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

> **Warning**
>
> Restoring a version takes effect immediately and replaces any current draft changes.

The new version includes the tool version selections saved with the restored assistant version. A tool set to **Latest** continues to use its newest published version. See [How versioning works with assistants and tools](/assistants/versioning/versioning-with-assistants-and-tools).

## Which version a call uses

* **Inbound calls** use the assistant's current published version. You cannot select another version for an inbound call.
* **Outbound and web calls** use the current published version by default. To use a specific published version, pass `assistantVersion` with `assistantId` in the [create call request](/api-reference/calls/create).

## Next steps

#### [Versioning overview](/assistants/versioning)

Save, publish, and restore versions of your assistants and tools.

#### [How versioning works with assistants and tools](/assistants/versioning/versioning-with-assistants-and-tools)

Choose the tool versions an assistant uses and learn how restoring an assistant affects them.
