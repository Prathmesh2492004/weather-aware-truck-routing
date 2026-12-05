import L from 'leaflet';
import { useEffect, useMemo, useRef } from 'react';
import { useMap } from 'react-leaflet';
import { colorFor } from '../lib/heatScales';

/**
 * ImageOverlay that positions a <canvas> instead of an <img>. The canvas has
 * one pixel per grid cell and the browser's bilinear scaling smooths it out
 * over the map, so redrawing for a new hour is just a few hundred pixel writes.
 */
const CanvasOverlay = L.ImageOverlay.extend({
  _initImage() {
    const el = (this._image = this._url);
    L.DomUtil.addClass(el, 'leaflet-image-layer');
    if (this._zoomAnimated) L.DomUtil.addClass(el, 'leaflet-zoom-animated');
    if (this.options.className) L.DomUtil.addClass(el, this.options.className);
    el.onselectstart = L.Util.falseFn;
    el.onmousemove = L.Util.falseFn;
  },
});

function sample(layer, hour, cell) {
  const h0 = Math.floor(hour);
  const h1 = Math.min(h0 + 1, layer.length - 1);
  const a = layer[h0][cell];
  const b = layer[h1][cell];
  if (a == null) return b;
  if (b == null) return a;
  return a + (b - a) * (hour - h0);
}

export default function HeatLayer({ heat, metric, hour, opacity = 1 }) {
  const map = useMap();
  const overlayRef = useRef(null);
  const opacityRef = useRef(opacity);
  opacityRef.current = opacity;

  const canvas = useMemo(() => {
    const el = document.createElement('canvas');
    el.width = heat.cols;
    el.height = heat.rows;
    return el;
  }, [heat]);

  useEffect(() => {
    const { north, south, east, west } = heat.bounds;
    const overlay = new CanvasOverlay(canvas, [[south, west], [north, east]], {
      className: 'heat-canvas',
      interactive: false,
      pane: 'tilePane',
      opacity: opacityRef.current,
    });
    overlay.addTo(map);
    overlayRef.current = overlay;
    return () => overlay.remove();
  }, [map, canvas, heat]);

  useEffect(() => {
    overlayRef.current?.setOpacity(opacity);
  }, [opacity]);

  useEffect(() => {
    const ctx = canvas.getContext('2d');
    const image = ctx.createImageData(heat.cols, heat.rows);
    const px = image.data;
    const layer = heat.layers[metric];
    const h = Math.max(0, Math.min(hour, layer.length - 1));

    heat.cells.forEach((cell, k) => {
      const value = sample(layer, h, k);
      if (value == null) return;
      const [r, g, b, a] = colorFor(metric, value);
      const i = cell * 4;
      px[i] = r;
      px[i + 1] = g;
      px[i + 2] = b;
      px[i + 3] = a * heat.fade[k];
    });
    ctx.putImageData(image, 0, 0);
  }, [canvas, heat, metric, hour]);

  return null;
}
