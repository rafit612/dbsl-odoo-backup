<!-- source: https://docs.vapi.ai/free-telephony.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Creating Free Phone Numbers

> Create free US phone numbers on Vapi for your assistants or squads, with your first number available before you add a payment method to your account.

This guide details how to create free phone numbers on the Vapi platform, which you can use with your assistants or squads.

> **Note**
>
> You get one free Vapi phone number, which you can create without a saved payment method, and your Success Package may include more. See [Pricing and Success Packages](/billing/pricing-and-success-packages#whats-included). Free Vapi numbers use US area codes and support US national calling only.

#### Open Phone Numbers

Open the [Dashboard](https://dashboard.vapi.ai/). Select **Phone Numbers**.

#### Choose a free Vapi number

Select **Create Phone Number**, then choose **Free Vapi Number** under **Phone Number Options**.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/3471b687aef52a6ffc705b124ca5b24a698d6abcc9ad4d6971598c26c95dd8e1/static/images/phone-numbers/free-telephony/phone-numbers-create-button-dashboard.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094509Z&X-Amz-Expires=604800&X-Amz-Signature=1715fe61fd05dba1887a3d61c1b987ea61508cc1703857e87708cc3b9079ae8e&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Enter an area code

Enter a supported US area code in **Area Code**. If the Dashboard displays **Payment method required**, add a payment method before continuing.

> **Note**
>
> Vapi-managed free phone numbers support US area codes. To use an international number, choose one of the import options under **Phone Number Options**.

![](https://fdr-prod-docs-files-public.s3.us-east-1.amazonaws.com/vapi.docs.buildwithfern.com/bb9fd732ea0847a9ed5e55db2c6de23bdbd218b59a3989092aec9f609dbecbe5/static/images/phone-numbers/free-telephony/create-free-vapi-number-dashboard.png?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Content-Sha256=UNSIGNED-PAYLOAD&X-Amz-Credential=AKIA6KXJSKKNFOCF7G4B%2F20261003%2Fus-east-1%2Fs3%2Faws4_request&X-Amz-Date=20261003T094509Z&X-Amz-Expires=604800&X-Amz-Signature=ccb364165d9c347dd6432a5facad2eecadbb49aac219967e34a6fd934e8f6058&X-Amz-SignedHeaders=host&x-amz-checksum-mode=ENABLED&x-id=GetObject)

#### Create the number

Select **Create**. Vapi assigns an available phone number with the area code you entered.

> **Note**
>
> It can take a few minutes for the phone number to become active. Calls will not work until activation is complete.

#### Assign inbound calls

Open the new phone number. Under **Inbound Settings**, choose the **Assistant** or **Squad** that should handle incoming calls, then select **Save**.

## Understand billing and usage restrictions

* **The number is free, but calls are not.** Calls and other platform usage consume credits and are billed according to [Vapi pricing](https://vapi.ai/pricing).
* **Free Vapi numbers are for US national use.** They cannot make international calls. For international use, [import a number from another provider](/phone-numbers/import-twilio).
* **Outbound calling not supported.** Free Vapi numbers are inbound only. Import a number from a supported telephony provider to make outbound calls. See [Outbound calling](/calls/outbound-calling).
* **Outbound Campaigns require an imported number.** Free Vapi numbers cannot be used to launch [Outbound Campaigns](/outbound-campaigns/quickstart).
* **Porting out is not supported.** A free Vapi number is provisioned on Vapi's own carrier accounts, not a carrier account you hold, so there is no account number or port-out PIN to request and the number cannot be ported to another carrier.
* **You are responsible for lawful use.** Obtain the required consent before making outbound calls and follow applicable calling, telemarketing, and do-not-call rules. See the [TCPA consent guide](/tcpa-consent) and [Vapi Terms of Service](https://vapi.ai/terms-of-service).

### Frequently Asked Questions

#### How many free Vapi phone numbers can I create?

You get one free Vapi phone number, and your Success Package may include more. See [Pricing and Success Packages](/billing/pricing-and-success-packages#whats-included). You can create your free number without a saved payment method.

#### Can I use a free Vapi number internationally?

No. Free Vapi numbers use US area codes and support US national calling only. Import a number from another provider for international use.

#### Does free mean calls cost nothing?

No. The Vapi-managed phone number is free, but calls and other platform usage still consume credits and are billed according to Vapi pricing.

#### Can I port a free Vapi number out to my own carrier account?

No. Free Vapi numbers are provisioned on Vapi's own carrier accounts, so there is no account number or port-out PIN Vapi can provide. To manage a number under your own carrier account, buy or port it into that provider directly, then [import it into Vapi](/phone-numbers/import-twilio).
