/** @odoo-module **/
import { Component, proxy, signal } from "@odoo/owl";
import { rpc } from "@web/core/network/rpc";

/** Personal todo list. Each user sees only their own items. */
export class WidgetTodo extends Component {
    static template = "dbsl_info_board.WidgetTodo";
    static props = {
        todos: { type: Array, optional: true },
    };

    setup() {
        this.inputRef = signal.ref();
        this.state = proxy({
            todos: [...(this.props.todos || [])],
            busy: false,
        });
    }

    get remaining() {
        return this.state.todos.filter((t) => !t.is_done).length;
    }

    async onAdd() {
        const el = this.inputRef();
        const name = (el?.value || "").trim();
        if (!name || this.state.busy) {
            return;
        }
        this.state.busy = true;
        try {
            const todo = await rpc("/web/dbsl_info_board/todo/add", { name });
            if (todo) {
                this.state.todos.unshift(todo);
                el.value = "";
            }
        } catch (error) {
            console.error("Could not add todo:", error);
        } finally {
            this.state.busy = false;
            el?.focus();
        }
    }

    onKeydown(ev) {
        if (ev.key === "Enter") {
            ev.preventDefault();
            this.onAdd();
        }
    }

    async onToggle(todo) {
        const next = !todo.is_done;
        todo.is_done = next;   // optimistic: the checkbox must feel instant
        try {
            await rpc("/web/dbsl_info_board/todo/toggle", {
                todo_id: todo.id,
                is_done: next,
            });
        } catch (error) {
            todo.is_done = !next;   // put it back if the server refused
            console.error("Could not update todo:", error);
        }
    }

    async onDelete(todo) {
        const index = this.state.todos.indexOf(todo);
        if (index === -1) {
            return;
        }
        this.state.todos.splice(index, 1);
        try {
            await rpc("/web/dbsl_info_board/todo/delete", { todo_id: todo.id });
        } catch (error) {
            this.state.todos.splice(index, 0, todo);
            console.error("Could not delete todo:", error);
        }
    }
}
