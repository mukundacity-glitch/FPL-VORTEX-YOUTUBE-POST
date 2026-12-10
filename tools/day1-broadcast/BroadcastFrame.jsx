import React from 'react';
import {AbsoluteFill, Img, staticFile} from 'remotion';
import tokens from './design-system/tokens.json';
import './broadcast.css';

const {colors, layout, typography} = tokens;

function cssVariables(theme) {
  const palette = tokens.themes[theme || tokens.defaultTheme];
  if (!palette) throw new Error(`Unknown VORTEX theme: ${theme}`);
  const colorVariables = Object.fromEntries(Object.entries(colors).map(([key, value]) => [`--color-${key}`, value]));
  const sizeVariables = Object.fromEntries(Object.entries(typography.size).map(([key, value]) => [`--size-${key}`, `${value}px`]));
  return {
    ...colorVariables,
    ...sizeVariables,
    '--font-heading': `"${typography.headingFamily}", "DejaVu Sans", sans-serif`,
    '--font-body': `"${typography.bodyFamily}", "DejaVu Sans", sans-serif`,
    '--font-formula': `"${typography.formulaFamily}", "DejaVu Sans", serif`,
    '--theme-primary': palette.primary,
    '--theme-secondary': palette.secondary,
    '--theme-accent': palette.accent,
    '--header-edge': `${layout.header.edge}px`,
    '--header-top': `${layout.header.top}px`,
    '--header-height': `${layout.header.height}px`,
    '--header-radius': `${layout.header.radius}px`,
    '--footer-edge': `${layout.footer.edge}px`,
    '--footer-top': `${layout.footer.top}px`,
    '--footer-image-offset': `${layout.footer.imageOffset}px`,
    '--content-top': `${layout.content.y}px`,
    '--content-bottom': `${tokens.canvas.height - layout.content.y - layout.content.height}px`,
  };
}

export default function BroadcastFrame({scene, subtitle, className = '', children}) {
  const title = scene.title || '';
  const {title: preferred, titleMin} = typography.size;
  const fontSize = Math.max(titleMin, Math.min(preferred, 1900 / Math.max(1, title.length)));
  return <AbsoluteFill className={`canvas ${className}`} style={cssVariables(scene.theme)}>
    {children}
    <header className="vortex-header">
      <Img className="vortex-header-logo" src={staticFile('brand/fpl-vortex.png')} alt="FPL VORTEX"/>
      <div className="vortex-heading">
        {scene.number != null && <div className="vortex-metadata">
          FPL VORTEX · DAY {scene.day} · SCENE {String(scene.number).padStart(2, '0')}
        </div>}
        {title && <h1 style={{fontSize}}>{title}</h1>}
        {subtitle && <div className="vortex-subtitle">{subtitle}</div>}
      </div>
      <div className="vortex-edition">
        {scene.label && <b className="vortex-gameweek">{scene.label}</b>}
        {scene.season && <span className="vortex-season">{scene.season}</span>}
      </div>
      <Img className="vortex-league-logo" src={staticFile('brand/premier-league.png')} alt="Premier League"/>
    </header>
    <footer className="vortex-footer">
      <Img src={staticFile('brand/social-footer.png')} alt="FPL VORTEX · YouTube @FPLVORTEX · X @FPLVORTEXM · Telegram t.me/FPLVortexDailyBot · Instagram @fplvortex"/>
    </footer>
  </AbsoluteFill>;
}
