// Generated from MY-FPL-DATA design_tokens.json 1.0.1; source 1d0ffcb7cc65f09412cc01334c432ef02c90b190; blob 38df5d5eabc86dfd5940f2b98200b864993859ba.
export const vortexTokens = {
  "version": "1.0.1",
  "colors": {
    "surfaces": {
      "canvas_primary": "#090E1A",
      "card_surface": "#111827",
      "elevated_surface": "#1A2438",
      "overlay_scrim": "rgba(9, 14, 26, 0.84)",
      "border_subtle": "rgba(148, 163, 184, 0.16)",
      "border_active": "rgba(16, 185, 129, 0.55)"
    },
    "text": {
      "primary": "#F8FAFC",
      "secondary": "#94A3B8",
      "muted": "#9CA3AF",
      "inverse": "#090E1A"
    },
    "brand_and_semantic": {
      "primary_accent": "#10B981",
      "secondary_accent": "#38BDF8",
      "highlight_gold": "#FBBF24",
      "positive": "#10B981",
      "warning": "#F59E0B",
      "danger": "#F43F5E"
    },
    "fdr_and_probability_scale": {
      "tier_1_very_easy": {
        "label": "Very Easy / High Prob",
        "fill": "#065F46",
        "accent_fill": "#A7F3D0",
        "text_on_fill": "#F8FAFC",
        "text_on_accent": "#090E1A"
      },
      "tier_2_easy": {
        "label": "Easy / Favorable",
        "fill": "#047857",
        "accent_fill": "#6EE7B7",
        "text_on_fill": "#F8FAFC",
        "text_on_accent": "#090E1A"
      },
      "tier_3_neutral": {
        "label": "Neutral / Moderate",
        "fill": "#1E293B",
        "accent_fill": "#FDE68A",
        "text_on_fill": "#F8FAFC",
        "text_on_accent": "#090E1A"
      },
      "tier_4_hard": {
        "label": "Tough / Caution",
        "fill": "#9A3412",
        "accent_fill": "#FDBA74",
        "text_on_fill": "#F8FAFC",
        "text_on_accent": "#090E1A"
      },
      "tier_5_very_hard": {
        "label": "Brutal / Avoid",
        "fill": "#881337",
        "accent_fill": "#FDA4AF",
        "text_on_fill": "#F8FAFC",
        "text_on_accent": "#090E1A"
      }
    },
    "contrast_guardrails": {
      "min_text_contrast_ratio": 4.5,
      "min_large_text_contrast_ratio": 3,
      "rule": "All text pairs must pass 4.5:1 against their actual composited background. Use inverse ink on light/accent fills; verify semantic foregrounds before use. Color never conveys meaning alone. Muted hierarchy is achieved through weight and placement, not opacity."
    }
  },
  "typography": {
    "families": {
      "display": {
        "primary": "Barlow Condensed",
        "fallback": "Oswald, Arial Narrow, sans-serif",
        "weights": [
          600,
          700,
          800
        ],
        "case": "uppercase"
      },
      "body": {
        "primary": "Plus Jakarta Sans",
        "fallback": "Inter, system-ui, sans-serif",
        "weights": [
          400,
          500,
          600,
          700
        ]
      },
      "numeric": {
        "primary": "JetBrains Mono",
        "fallback": "Inter, monospace",
        "weights": [
          500,
          600,
          700
        ],
        "font_variant_numeric": "tabular-nums lining-nums"
      }
    },
    "scales_px": {
      "video_4k_3840x2160": {
        "hero_kpi": 132,
        "page_title": 72,
        "section_heading": 46,
        "card_title": 36,
        "table_header": 26,
        "table_cell": 30,
        "caption_subtitle": 28
      },
      "video_short_1080x1920": {
        "hero_kpi": 96,
        "page_title": 56,
        "section_heading": 38,
        "card_title": 30,
        "table_header": 22,
        "table_cell": 26,
        "caption_subtitle": 26
      }
    },
    "font_policy": "Bundle licensed font files with pinned checksums; preflight actual font face and glyph coverage offline. Reject implicit bitmap/default font fallback. Measure rendered text bounds; use explicit tested fallback or fail QA."
  },
  "layout": {
    "landscape_4k": {
      "top": 5,
      "bottom": 5,
      "left": 5,
      "right": 5
    },
    "vertical_short": {
      "top": 9,
      "bottom": 16,
      "left": 6,
      "right": 8
    }
  }
} as const;
export const vortexCssVariables = {
  "--vx-surface-canvas-primary": "#090E1A",
  "--vx-surface-card-surface": "#111827",
  "--vx-surface-elevated-surface": "#1A2438",
  "--vx-surface-overlay-scrim": "rgba(9, 14, 26, 0.84)",
  "--vx-surface-border-subtle": "rgba(148, 163, 184, 0.16)",
  "--vx-surface-border-active": "rgba(16, 185, 129, 0.55)",
  "--vx-text-primary": "#F8FAFC",
  "--vx-text-secondary": "#94A3B8",
  "--vx-text-muted": "#9CA3AF",
  "--vx-text-inverse": "#090E1A",
  "--vx-semantic-primary-accent": "#10B981",
  "--vx-semantic-secondary-accent": "#38BDF8",
  "--vx-semantic-highlight-gold": "#FBBF24",
  "--vx-semantic-positive": "#10B981",
  "--vx-semantic-warning": "#F59E0B",
  "--vx-semantic-danger": "#F43F5E",
  "--vx-fdr-1-fill": "#065F46",
  "--vx-fdr-1-accent-fill": "#A7F3D0",
  "--vx-fdr-1-text-on-fill": "#F8FAFC",
  "--vx-fdr-1-text-on-accent": "#090E1A",
  "--vx-fdr-2-fill": "#047857",
  "--vx-fdr-2-accent-fill": "#6EE7B7",
  "--vx-fdr-2-text-on-fill": "#F8FAFC",
  "--vx-fdr-2-text-on-accent": "#090E1A",
  "--vx-fdr-3-fill": "#1E293B",
  "--vx-fdr-3-accent-fill": "#FDE68A",
  "--vx-fdr-3-text-on-fill": "#F8FAFC",
  "--vx-fdr-3-text-on-accent": "#090E1A",
  "--vx-fdr-4-fill": "#9A3412",
  "--vx-fdr-4-accent-fill": "#FDBA74",
  "--vx-fdr-4-text-on-fill": "#F8FAFC",
  "--vx-fdr-4-text-on-accent": "#090E1A",
  "--vx-fdr-5-fill": "#881337",
  "--vx-fdr-5-accent-fill": "#FDA4AF",
  "--vx-fdr-5-text-on-fill": "#F8FAFC",
  "--vx-fdr-5-text-on-accent": "#090E1A",
  "--vx-font-display": "\"Barlow Condensed\", Oswald, Arial Narrow, sans-serif",
  "--vx-font-body": "\"Plus Jakarta Sans\", \"Inter Variable\", Inter, system-ui, sans-serif",
  "--vx-font-numeric": "\"JetBrains Mono\", Inter, monospace"
} as const;
