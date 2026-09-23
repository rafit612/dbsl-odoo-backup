/** @odoo-module **/
/**
 * Reusable mini visual primitives for the Installment dashboard.
 * All components are pure Owl + SVG; no extra libraries.
 *
 *   <Sparkline points="[1,4,2,8,5,9]" color="'#16a34a'"/>
 *   <ProgressRing pct="65" label="'65%'" color="'#16a34a'"/>
 *   <Funnel stages="[{label:'Draft', count:5}, ...]"/>
 *   <Gauge pct="78"/>           // half-circle gauge with needle
 */

import { Component } from "@odoo/owl";

export class Sparkline extends Component {
    static template = "installment_management.Sparkline";
    static props = {
        points: { type: Array, optional: true },
        width:  { type: Number, optional: true },
        height: { type: Number, optional: true },
        color:  { type: String, optional: true },
        fill:   { type: String, optional: true },
    };
    static defaultProps = { points: [], width: 100, height: 28, color: "#16a34a", fill: "rgba(22,163,74,0.12)" };

    get pathData() {
        const pts = (this.props.points || []).filter(p => typeof p === "number");
        if (pts.length === 0) return { line: "", area: "", show: false };
        const w = this.props.width;
        const h = this.props.height;
        const max = Math.max(...pts, 1);
        const min = Math.min(...pts, 0);
        const range = max - min || 1;
        const step = pts.length > 1 ? w / (pts.length - 1) : w;
        const coords = pts.map((p, i) => {
            const x = i * step;
            const y = h - ((p - min) / range) * (h - 4) - 2;
            return [x.toFixed(2), y.toFixed(2)];
        });
        const line = coords.map(c => c.join(",")).join(" ");
        const area = `${coords[0][0]},${h} ${line} ${coords[coords.length - 1][0]},${h}`;
        return { line, area, show: true };
    }
}

export class ProgressRing extends Component {
    static template = "installment_management.ProgressRing";
    static props = {
        pct:    { type: Number, optional: true },
        size:   { type: Number, optional: true },
        stroke: { type: Number, optional: true },
        color:  { type: String, optional: true },
        bg:     { type: String, optional: true },
        label:  { type: String, optional: true },
    };
    static defaultProps = { pct: 0, size: 88, stroke: 9, color: "#16a34a", bg: "#eef0f3", label: "" };

    get circle() {
        const r = (this.props.size - this.props.stroke) / 2;
        const c = 2 * Math.PI * r;
        const pct = Math.max(0, Math.min(100, this.props.pct || 0));
        return {
            r,
            c,
            offset: c - (pct / 100) * c,
            cx: this.props.size / 2,
            cy: this.props.size / 2,
        };
    }
    get displayLabel() {
        return this.props.label || `${Math.round(this.props.pct || 0)}%`;
    }
}

export class Funnel extends Component {
    static template = "installment_management.Funnel";
    static props = {
        stages: { type: Array, optional: true },
    };
    static defaultProps = { stages: [] };

    get rows() {
        const max = Math.max(...this.props.stages.map(s => s.count || 0), 1);
        const palette = ["#94a3b8", "#0ea5e9", "#7c3aed", "#16a34a", "#ef4444"];
        return this.props.stages.map((s, i) => ({
            label: s.label,
            count: s.count || 0,
            pct: ((s.count || 0) / max) * 100,
            color: palette[i % palette.length],
        }));
    }
}

export class Gauge extends Component {
    static template = "installment_management.Gauge";
    static props = {
        pct:   { type: Number, optional: true },
        label: { type: String, optional: true },
    };
    static defaultProps = { pct: 0, label: "" };

    /** Map 0..100 % to needle angle -90° (left) → +90° (right) */
    get needleAngle() {
        const p = Math.max(0, Math.min(100, this.props.pct || 0));
        return -90 + (p * 180) / 100;
    }
    get color() {
        const p = this.props.pct || 0;
        if (p < 33) return "#ef4444";
        if (p < 66) return "#f59e0b";
        return "#16a34a";
    }
}
