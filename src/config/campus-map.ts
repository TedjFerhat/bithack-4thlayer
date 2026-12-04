export const CAMPUS_CAMERA = {
  center: [7.718, 36.814] as [number, number],
  zoom: 17.3,
  pitch: 45,
  bearing: -15,
};

export interface BlocMapAnchor {
  code: "BLOC-H" | "BLOC-K" | "BLOC-J";
  name: "Bloc H" | "Bloc K" | "Bloc J";
  coordinates: [number, number];
  flyToZoom: number;
  markerAnchor: "top-right" | "bottom-left" | "top-left";
  markerOffset: [number, number];
}

export const BLOC_MAP_ANCHORS: readonly BlocMapAnchor[] = [
  {
    code: "BLOC-H",
    name: "Bloc H",
    coordinates: [7.719739, 36.812716],
    flyToZoom: 19.2,
    markerAnchor: "bottom-left",
    markerOffset: [-10, -14],
  },
  {
    code: "BLOC-K",
    name: "Bloc K",
    coordinates: [7.71963, 36.812711],
    flyToZoom: 19.2,
    markerAnchor: "top-left",
    markerOffset: [-26, 16],
  },
  {
    code: "BLOC-J",
    name: "Bloc J",
    coordinates: [7.719835, 36.812824],
    flyToZoom: 19.2,
    markerAnchor: "bottom-left",
    markerOffset: [20, -24],
  },
] as const;

export const DEPARTMENT_LANDMARKS = [
  {
    id: "dept-info",
    labelFr: "Département Informatique",
    labelAr: "قسم الإعلام الآلي",
    labelEn: "Computer Science Dept.",
    coordinates: [7.719456, 36.812945] as [number, number],
  },
  {
    id: "dept-elec",
    labelFr: "Département Électronique",
    labelAr: "قسم الإلكترونيك",
    labelEn: "Electronics Dept.",
    coordinates: [7.718512, 36.814232] as [number, number],
  },
] as const;

export const DIPLOMA_PRESETS = [
  "Double Diplomation L2",
  "MIAGE L2",
] as const;
