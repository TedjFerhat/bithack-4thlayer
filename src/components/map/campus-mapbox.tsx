"use client";

import { useEffect, useRef } from "react";
import mapboxgl from "mapbox-gl";
import "mapbox-gl/dist/mapbox-gl.css";
import {
  BLOC_MAP_ANCHORS,
  CAMPUS_CAMERA,
  DEPARTMENT_LANDMARKS,
  type BlocMapAnchor,
} from "@/config/campus-map";
import type { PropertyUnitOut, RoomOut } from "@/lib/api";
import type { Locale } from "@/lib/i18n";
import type { ThemeMode } from "@/lib/theme";

interface CampusMapboxProps {
  theme: ThemeMode;
  locale: Locale;
  buildings: PropertyUnitOut[];
  rooms: RoomOut[];
  selectedBlocCode: BlocMapAnchor["code"] | null;
  onSelectBloc: (code: BlocMapAnchor["code"]) => void;
  missingTokenMessage: string;
}

function add3DBuildingsLayer(map: mapboxgl.Map, theme: ThemeMode) {
  if (map.getLayer("ubma-3d-buildings")) return;
  const layers = map.getStyle()?.layers;
  const labelLayerId = layers?.find(
    (layer) =>
      layer.type === "symbol" &&
      Boolean((layer.layout as Record<string, unknown> | undefined)?.["text-field"]),
  )?.id;

  if (!map.getSource("composite")) return;

  map.addLayer(
    {
      id: "ubma-3d-buildings",
      source: "composite",
      "source-layer": "building",
      filter: ["==", "extrude", "true"],
      type: "fill-extrusion",
      minzoom: 15,
      paint: {
        "fill-extrusion-color": theme === "dark" ? "#1e293b" : "#cbd5e1",
        "fill-extrusion-height": [
          "interpolate",
          ["linear"],
          ["zoom"],
          15,
          0,
          15.05,
          ["get", "height"],
        ],
        "fill-extrusion-base": [
          "interpolate",
          ["linear"],
          ["zoom"],
          15,
          0,
          15.05,
          ["get", "min_height"],
        ],
        "fill-extrusion-opacity": 0.78,
      },
    },
    labelLayerId,
  );
}

export function CampusMapbox({
  theme,
  locale,
  buildings,
  rooms,
  selectedBlocCode,
  onSelectBloc,
  missingTokenMessage,
}: CampusMapboxProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<mapboxgl.Map | null>(null);
  const markersRef = useRef<mapboxgl.Marker[]>([]);
  const onSelectBlocRef = useRef(onSelectBloc);
  const token = process.env.NEXT_PUBLIC_MAPBOX_TOKEN ?? "";

  useEffect(() => {
    onSelectBlocRef.current = onSelectBloc;
  }, [onSelectBloc]);

  useEffect(() => {
    if (!token || !containerRef.current) return;
    mapboxgl.accessToken = token;

    const map = new mapboxgl.Map({
      container: containerRef.current,
      style:
        theme === "dark"
          ? "mapbox://styles/mapbox/dark-v11"
          : "mapbox://styles/mapbox/light-v11",
      center: CAMPUS_CAMERA.center,
      zoom: CAMPUS_CAMERA.zoom,
      pitch: CAMPUS_CAMERA.pitch,
      bearing: CAMPUS_CAMERA.bearing,
      antialias: true,
    });

    map.addControl(
      new mapboxgl.NavigationControl({ visualizePitch: true }),
      "bottom-right",
    );

    map.on("style.load", () => {
      add3DBuildingsLayer(map, theme);
    });

    mapRef.current = map;

    return () => {
      for (const m of markersRef.current) {
        m.remove();
      }
      markersRef.current = [];
      map.remove();
      mapRef.current = null;
    };
  }, [token, theme]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    if (selectedBlocCode) {
      const anchor = BLOC_MAP_ANCHORS.find((b) => b.code === selectedBlocCode);
      if (anchor) {
        map.flyTo({
          center: anchor.coordinates,
          zoom: anchor.flyToZoom,
          pitch: 52,
          bearing: -15,
          duration: 900,
          essential: true,
        });
      }
    } else {
      map.flyTo({
        center: CAMPUS_CAMERA.center,
        zoom: CAMPUS_CAMERA.zoom,
        pitch: CAMPUS_CAMERA.pitch,
        bearing: CAMPUS_CAMERA.bearing,
        duration: 850,
        essential: true,
      });
    }
  }, [selectedBlocCode]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;

    for (const m of markersRef.current) {
      m.remove();
    }
    markersRef.current = [];

    for (const anchor of BLOC_MAP_ANCHORS) {
      const unit = buildings.find((b) => b.code === anchor.code);
      const blocRooms = unit
        ? rooms.filter((r) => r.building_id === unit.id)
        : [];
      const availableCount = blocRooms.filter(
        (r) => r.status === "disponible",
      ).length;
      const maintCount = blocRooms.filter(
        (r) => r.status === "maintenance",
      ).length;
      const isSelected = selectedBlocCode === anchor.code;

      const rootEl = document.createElement("button");
      rootEl.type = "button";
      rootEl.setAttribute("aria-label", anchor.name);
      rootEl.className = "group relative flex items-center gap-2 focus:outline-none";

      const dotEl = document.createElement("span");
      dotEl.className = isSelected
        ? "h-4 w-4 rounded-full border-2 border-white bg-[#10b981] shadow-[0_0_0_6px_rgba(16,185,129,0.28)]"
        : "h-3.5 w-3.5 rounded-full border-2 border-white bg-[#0e8a4e] shadow-[0_0_0_4px_rgba(14,138,78,0.22)] transition group-hover:scale-110";

      const cardEl = document.createElement("div");
      cardEl.className = isSelected
        ? "lg-modal flex items-center gap-2 rounded-xl border border-[#10b981] px-3 py-1.5 text-start shadow-xl"
        : "lg-panel flex items-center gap-2 rounded-xl px-2.5 py-1.5 text-start shadow-lg transition group-hover:border-[#10b981]";

      const titleEl = document.createElement("span");
      titleEl.className =
        "font-mono text-xs font-bold tracking-tight text-[var(--text-primary)] whitespace-nowrap";
      titleEl.textContent = anchor.name;

      const statsEl = document.createElement("span");
      statsEl.className =
        "tabular-nums rounded-md bg-[var(--ubma-emerald-soft)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--ubma-emerald)]";
      statsEl.textContent = `${availableCount}/${blocRooms.length}`;

      cardEl.appendChild(titleEl);
      cardEl.appendChild(statsEl);

      if (maintCount > 0) {
        const maintEl = document.createElement("span");
        maintEl.className =
          "tabular-nums rounded-md bg-[var(--ubma-crimson-soft)] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[var(--ubma-crimson)]";
        maintEl.textContent = `${maintCount}M`;
        cardEl.appendChild(maintEl);
      }

      rootEl.appendChild(dotEl);
      rootEl.appendChild(cardEl);
      rootEl.addEventListener("click", () => {
        onSelectBlocRef.current(anchor.code);
      });

      const marker = new mapboxgl.Marker({
        element: rootEl,
        anchor: anchor.markerAnchor,
        offset: anchor.markerOffset,
      })
        .setLngLat(anchor.coordinates)
        .addTo(map);

      markersRef.current.push(marker);
    }

    for (const dept of DEPARTMENT_LANDMARKS) {
      const el = document.createElement("div");
      el.className =
        "lg-chip pointer-events-none flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-[11px] font-medium text-[var(--ubma-blue)] shadow";
      const dot = document.createElement("span");
      dot.className = "h-2 w-2 rounded-full bg-[var(--ubma-blue)]";
      const label = document.createElement("span");
      label.className = "whitespace-nowrap";
      label.textContent =
        locale === "ar"
          ? dept.labelAr
          : locale === "en"
            ? dept.labelEn
            : dept.labelFr;
      el.appendChild(dot);
      el.appendChild(label);

      const marker = new mapboxgl.Marker({ element: el, anchor: "bottom" })
        .setLngLat(dept.coordinates)
        .addTo(map);
      markersRef.current.push(marker);
    }
  }, [buildings, rooms, selectedBlocCode, locale]);

  if (!token) {
    return (
      <div className="lg-panel flex h-full min-h-[520px] items-center justify-center rounded-3xl p-8 text-center text-sm text-[var(--ubma-crimson)]">
        {missingTokenMessage}
      </div>
    );
  }

  return (
    <div
      ref={containerRef}
      className="h-full min-h-[540px] w-full overflow-hidden rounded-3xl border border-[var(--glass-border-subtle)]"
    />
  );
}
