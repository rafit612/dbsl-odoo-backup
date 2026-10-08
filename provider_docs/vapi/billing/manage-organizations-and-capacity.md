<!-- source: https://docs.vapi.ai/billing/manage-organizations-and-capacity.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Manage organizations and capacity

> Learn how subscriptions provide organization capacity, how to create, move, and delete organizations, and what to resolve before reducing capacity.

Under the current pricing model, a subscription groups usage-based billing, an optional Success Package, add-ons, and one or more organizations. Usage only and each Success Package determine how many organizations the subscription can contain.

> **Note**
>
> Customers on the legacy pay-as-you-go model use the earlier structure. Each organization has its own subscription and a separate concurrency limit.

## Prerequisites

* An **Admin** role in the organization.

## Organization capacity

Organization capacity is the number of organizations that a subscription can contain. Usage only and each Success Package include an organization allowance. An organization add-on increases that allowance.

Creating another organization requires available capacity in the subscription.

## Create an organization

Create an organization to separate workspaces, teams, or environments under the same subscription.

#### Open Organizations

In the [Vapi Dashboard](https://dashboard.vapi.ai), open **Organizations**, then select **New organization**.

#### Enter the details

Enter a name and admin email, and choose the subscription the organization belongs to.

![New organization dialog with name, admin email, and subscription fields](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/3f8445f5e13e86bfebcba38fe3bd346ff85c188f9ad636429d242c9b592a4b6f/static/images/billing/billing-new-organization.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T095306Z&X-Amz-Expires=604800&X-Amz-Signature=05d19711df4d0244200813999f62f7c9823fe4454276b5db79b374a4cbe90264&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Create

Select **Create organization**.

If no capacity remains, purchase an organization add-on or upgrade your Success Package before creating another organization. See [Buy capacity add-ons](/billing/manage-packages-and-add-ons#buy-capacity-add-ons).

## Switch organizations

Switch the active organization to work with its assistants and settings, and to access billing for its subscription.

#### Open the organization switcher

In the [Vapi Dashboard](https://dashboard.vapi.ai), select the current organization name to open the organization switcher.

#### Select an organization

Search for or select the organization you want. The Dashboard switches to that organization's context.

## Shared entitlements

Some entitlements apply across the subscription instead of to each organization separately. For example, concurrent call lines are shared by all organizations in the subscription.

Other entitlements can apply to each organization. Check the Success Package summary or your Premier agreement to confirm how a specific entitlement is measured.

## Delete an organization

> **Warning**
>
> Deleting an organization permanently removes its contents. Confirm that you no longer need its assistants, phone numbers, files, and other resources before deleting it.

Delete an organization you no longer need, for example to free an organization slot before reducing capacity.

#### Open the organization

In **Organizations** or **Org settings**, open the organization's menu and select **Delete organization from subscription**.

#### Confirm the organization

Type the organization name to confirm.

#### Delete

Select **Delete** to remove the organization permanently.

## Reduce capacity or downgrade

Reducing organization capacity does not remove organizations automatically. Delete enough organizations before reducing capacity below the number in use.

A Success Package downgrade can also reduce organization capacity and shared entitlements. Resolve any capacity conflict before confirming the downgrade. See [Downgrade or remove a Success Package](/billing/manage-packages-and-add-ons#downgrade-or-remove-a-success-package).

## Premier Success Package

Organization capacity and related entitlements for the Premier Success Package depend on the customer agreement. Contact your account team to change custom limits.

## Related

#### [Pricing and Success Packages](/billing/pricing-and-success-packages)

Compare Usage only, Core, Pro, and Premier.

#### [Manage Success Packages and add-ons](/billing/manage-packages-and-add-ons)

Change your Success Package and buy capacity or compliance add-ons.
