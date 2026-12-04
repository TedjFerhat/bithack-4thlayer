export const CAMPUS_CAMERA = {
  center: [7.71924, 36.81374] as [number, number],
  zoom: 17.5,
  pitch: 45,
  bearing: -15,
};

export type BuildingAnchorCode =
  | "BLOC-H"
  | "BLOC-J"
  | "BLOC-K"
  | "DEPT-INFO"
  | "DEPT-ELEC";

export interface BlocMapAnchor {
  code: BuildingAnchorCode;
  name: string;
  nameAr: string;
  nameEn: string;
  coordinates: [number, number];
  flyToZoom: number;
  markerAnchor: "top-right" | "bottom-left" | "top-left" | "bottom";
  markerOffset: [number, number];
}

export const BLOC_MAP_ANCHORS: readonly BlocMapAnchor[] = [
  {
    code: "BLOC-H",
    name: "Bloc H",
    nameAr: "المبنى H",
    nameEn: "Bloc H",
    coordinates: [7.7188467, 36.813809],
    flyToZoom: 18.5,
    markerAnchor: "bottom-left",
    markerOffset: [0, -6],
  },
  {
    code: "BLOC-J",
    name: "Bloc J",
    nameAr: "المبنى J",
    nameEn: "Bloc J",
    coordinates: [7.719526, 36.8135221],
    flyToZoom: 19.1,
    markerAnchor: "bottom-left",
    markerOffset: [0, -6],
  },
  {
    code: "BLOC-K",
    name: "Bloc K",
    nameAr: "المبنى K",
    nameEn: "Bloc K",
    coordinates: [7.719703331910377, 36.81310691483757],
    flyToZoom: 19.0,
    markerAnchor: "bottom-left",
    markerOffset: [0, -6],
  },
  {
    code: "DEPT-INFO",
    name: "Département Informatique",
    nameAr: "قسم الإعلام الآلي",
    nameEn: "Computer Science Dept.",
    coordinates: [7.7186855, 36.8140651],
    flyToZoom: 19.0,
    markerAnchor: "bottom-left",
    markerOffset: [0, -6],
  },
  {
    code: "DEPT-ELEC",
    name: "Département Électronique",
    nameAr: "قسم الإلكترونيك",
    nameEn: "Electronics Dept.",
    coordinates: [7.719448, 36.8142105],
    flyToZoom: 18.5,
    markerAnchor: "bottom-left",
    markerOffset: [0, -6],
  },
] as const;

export const DIPLOMA_PRESETS = [
  "Double Diplomation L2",
  "MIAGE L2",
] as const;
