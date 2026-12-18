import axios from "axios";
const thbFormatter = new Intl.NumberFormat("th-TH", {
  style: "currency",
  currency: "THB",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export function formatCurrency(value: number | string | null | undefined): string {
  return thbFormatter.format(Number(value ?? 0));
}

export const api = axios.create({
  baseURL: import.meta.env.VITE_API_URL || "http://localhost:8000/api",
});
api.interceptors.request.use((config) => {
  const token = localStorage.getItem("stockflow-token");
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});
export type Product = {
  id: number;
  sku: string;
  name: string;
  category: string;
  price: string;
  stock: number;
  description?: string;
  is_active?: boolean;
};
export type Order = {
  id: number;
  customer_name: string;
  status: string;
  total: string;
  created_at?: string;
};
