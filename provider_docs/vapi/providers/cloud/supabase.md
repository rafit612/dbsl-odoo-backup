<!-- source: https://docs.vapi.ai/providers/cloud/supabase.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Supabase S3 Storage

> Store Vapi call recordings in Supabase Storage by configuring your Supabase credential and bucket in Cloud Providers, uploading recordings when a call ends.

Your assistants can be configured to record chat conversations and upload
the recordings to a bucket in Supabase Storage when the conversation ends.  You will
need to configure the credential and bucket settings in the "Cloud Providers"
section of the "Provider Credentials" page in the Vapi dashboard.

See these [instructions](https://supabase.com/docs/guides/storage/s3/authentication) for generating Supabase tokens and access keys, and finding your endpoint and region.

## Credential Settings

| Setting                   | Description                                                                                                                                                                                                               |
| ------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Bucket Name               | The name of the bucket in Supabase Storage to upload recordings to                                                                                                                                                        |
| Storage Region            | The region of the Supabase project                                                                                                                                                                                        |
| Storage Endpoint          | The endpoint of the Supabase Storage to upload recordings to                                                                                                                                                              |
| Bucket Path Prefix        | An optional path prefix for recordings uploaded to the bucket. Supports [LiquidJS Date format](https://liquidjs.com/filters/date.html) templating - for example, `{{ "now" \| date: "%Y/%m/%d" }}` renders as YYYY/MM/DD. |
| Storage Access Key ID     | The access key id for Supabase Storage                                                                                                                                                                                    |
| Storage Secret Access Key | The secret access key for Supabase Storage, associated with the access key id                                                                                                                                             |

## Example

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/e54f99e21c0cdb7315be798c09df9f763232899e36259539688aff4a99cb752a/static/images/credentials/provider/cloud-provider-supabase-s3.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095316Z&X-Amz-Expires=604800&X-Amz-Signature=0a8581119548650e2d8bc639a02469b10ba0af3981de356c746a029a3f53d72a&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)
