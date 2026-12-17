import { get } from "./api";
import type { Department } from "./types";
import { useQuery } from "./useQuery";

export const useDepartments = () => useQuery(() => get<Department[]>("/departments"), []);
