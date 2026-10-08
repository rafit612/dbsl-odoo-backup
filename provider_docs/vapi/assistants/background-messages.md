<!-- source: https://docs.vapi.ai/assistants/background-messages.md -->

> For clean Markdown of any page, append .md to the page URL.
> For a complete documentation index, see https://docs.vapi.ai/llms.txt.
> For AI client integration (Claude Code, Cursor, etc.), connect to the MCP server at https://docs.vapi.ai/_mcp/server.

# Background messages

> Silently add information to a Vapi call's chat history without notifying the user, logging button presses, actions, or context updates during the conversation.

## Overview

Background messages let you add information to the chat history without interrupting or notifying the user. This is useful for logging actions, tracking background events, or updating conversation context silently.

For example, you might want to log when a user presses a button or when a background process updates the conversation. These messages help you keep a complete record of the conversation and system events, all without disrupting the user experience.

#### Add a Button to Trigger the Message

Add a button to your interface with an `onClick` event handler that will call a function to send the system message:

```html
<button id="log-action" onClick="logUserAction()">Log Action</button>
```

#### Log the Action as a System Message

When the button is clicked, the `logUserAction` function will silently insert a system message into the chat history:

```js
function logUserAction() {
  // Function to log the user action
  vapi.send({
    type: "add-message",
    message: {
      role: "system",
      content: "The user has pressed the button, say peanuts",
    },
  });
}
```

* `vapi.send`: The primary function to interact with your assistant, handling various requests or commands.
* `type: "add-message"`: Specifies the command to add a new message.
* `message`: This is the actual message that you want to add to the message history.
  * `role`: "system" Designates the message origin as 'system', ensuring the addition is unobtrusive. Other possible values of role are 'user' | 'assistant' | 'tool' | 'function'
  * `content`: The actual message text to be added.

#### Practical Use Cases

* Silent logging of user activities.
* Contextual updates in conversations triggered by background processes.
* Non-intrusive user experience enhancements through additional information provision.
