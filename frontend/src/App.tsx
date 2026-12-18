import { useEffect, useRef, useState } from "react";
import {
  NavLink,
  Navigate,
  Route,
  Routes,
  useNavigate,
  useParams,
} from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, Product, Order, formatCurrency } from "./api";
import {
  Activity,
  Boxes,
  CreditCard,
  LayoutDashboard,
  LogOut,
  Menu,
  Package,
  Search,
  ShoppingCart,
  Users,
  X,
} from "lucide-react";

function Login({ onLogin }: { onLogin: () => void }) {
  const [email, setEmail] = useState(""),
    [password, setPassword] = useState(""),
    [fullName, setFullName] = useState(""),
    [registering, setRegistering] = useState(false),
    [error, setError] = useState("");
  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    try {
      if (registering) await api.post("/auth/register", { email, full_name: fullName, password });
      const { data } = await api.post("/auth/login", { email, password });
      localStorage.setItem("stockflow-token", data.access_token);
      onLogin();
    } catch {
      setError("Unable to sign in. Check your details and API connection.");
    }
  }
  return (
    <div className="login-screen">
      <form className="login-card" onSubmit={submit}>
        <div className="brand-mark">S</div>
        <h1>{registering ? "Create your workspace" : "Welcome to StockFlow"}</h1>
        <p>{registering ? "Create a staff account for this workspace." : "Sign in to manage your operations."}</p>
        {registering && <label>Full name<input value={fullName} onChange={e=>setFullName(e.target.value)} required maxLength={160}/></label>}
        <label>
          Email
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            required
          />
        </label>
        <label>
          Password
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            required
          />
        </label>
        {error && <div className="error">{error}</div>}
        <button className="primary full">{registering ? "Create account" : "Sign in"}</button>
        <button type="button" className="login-switch" onClick={()=>{setError("");setRegistering(!registering)}}>{registering ? "Already have an account? Sign in" : "Set up a new workspace account"}</button>
      </form>
    </div>
  );
}

function App() {
  const [auth, setAuth] = useState(!!localStorage.getItem("stockflow-token")),
    [mobile, setMobile] = useState(false);
  const nav = useNavigate();
  useEffect(() => {
    if (!auth) return;
    api.get("/auth/me").catch(() => {
      localStorage.removeItem("stockflow-token");
      setAuth(false);
    });
  }, [auth]);
  if (!auth) return <Login onLogin={() => setAuth(true)} />;
  const links = [
    ["Overview", "/", LayoutDashboard],
    ["Products", "/products", Package],
    ["Inventory", "/inventory", Boxes],
    ["Orders", "/orders", ShoppingCart],
    ["Payments", "/payments", CreditCard],
    ["Users", "/users", Users],
  ] as const;
  function logout() {
    localStorage.removeItem("stockflow-token");
    setAuth(false);
    nav("/");
  }
  return (
    <div className="shell">
      <aside className={`sidebar ${mobile ? "open" : ""}`}>
        <div className="brand">
          <span className="brand-mark">S</span>
          <span>
            stockflow<small>OPERATIONS</small>
          </span>
          <button className="mobile-close" onClick={() => setMobile(false)}>
            <X />
          </button>
        </div>
        <div className="workspace">WORKSPACE</div>
        <nav>
          {links.map(([label, path, Icon]) => (
            <NavLink
              key={path}
              to={path}
              end={path === "/"}
              onClick={() => setMobile(false)}
            >
              <Icon size={18} />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="avatar">AD</div>
          <div className="user-label">
            <b>Workspace Admin</b>
            <span>Administrator</span>
          </div>
          <button className="icon-btn" title="Sign out" onClick={logout}>
            <LogOut size={17} />
          </button>
        </div>
      </aside>
      {mobile && <div className="scrim" onClick={() => setMobile(false)} />}
      <main className="main">
        <header className="topbar">
          <button className="menu-btn" onClick={() => setMobile(true)}>
            <Menu />
          </button>
          <div className="crumb">
            Workspace <span>/</span> <b>Operations</b>
          </div>
          <div className="top-actions">
            <div className="search">
              <Search size={16} />
              <input placeholder="Search anything..." />
            </div>
            <div className="avatar small-avatar">AD</div>
          </div>
        </header>
        <div className="content">
          <Routes>
            <Route path="/" element={<Dashboard />} />
            <Route path="/products" element={<Products />} />
            <Route path="/inventory" element={<InventoryPage />} />
            <Route path="/orders" element={<Orders />} />
            <Route path="/orders/:orderId" element={<OrderDetails />} />
            <Route path="/payments" element={<Payments />} />
            <Route path="/users" element={<UsersPage />} />
            <Route path="*" element={<Navigate to="/" />} />
          </Routes>
        </div>
      </main>
    </div>
  );
}

function Heading({
  title,
  subtitle,
  action,
}: {
  title: string;
  subtitle: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="page-heading">
      <div>
        <h1>{title}</h1>
        <p>{subtitle}</p>
      </div>
      {action}
    </div>
  );
}
function Pagination({ page, limit, total, onPageChange }: { page: number; limit: number; total: number; onPageChange: (page: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / limit));
  const start = total === 0 ? 0 : (page - 1) * limit + 1;
  const end = Math.min(page * limit, total);
  return <div className="pagination"><span>Showing {start}–{end} of {total}</span><div><button className="secondary" disabled={page <= 1} onClick={() => onPageChange(page - 1)}>Previous</button><span>Page {page} of {pages}</span><button className="secondary" disabled={page >= pages} onClick={() => onPageChange(page + 1)}>Next</button></div></div>;
}
function Stat({
  label,
  value,
  note,
  icon: Icon,
  tone,
}: {
  label: string;
  value: string | number;
  note: string;
  icon: any;
  tone: string;
}) {
  return (
    <div className="stat-card">
      <div className={`stat-icon ${tone}`}>
        <Icon size={19} />
      </div>
      <span className="stat-label">{label}</span>
      <strong>{value}</strong>
      <small>{note}</small>
    </div>
  );
}
function Status({ value }: { value: string }) {
  return <span className={`status ${value.toLowerCase()}`}>{value}</span>;
}
function Dashboard() {
  const { data, isLoading, error } = useQuery({
    queryKey: ["dashboard"],
    queryFn: async () => (await api.get("/dashboard")).data,
  });
  return (
    <>
      <Heading
        title="Good morning, Admin"
        subtitle="Here’s what’s happening with your store today."
        action={
          <button className="secondary" onClick={() => location.reload()}>
            <Activity size={16} /> Refresh
          </button>
        }
      />
      {error && (
        <div className="error">
          Could not load dashboard. Check that the API and database are running.
        </div>
      )}
      <div className="stats">
        <Stat
          label="Total revenue (THB)"
          value={
            isLoading
              ? "—"
              : formatCurrency(data?.revenue)
          }
          note="From successful payments"
          icon={CreditCard}
          tone="purple"
        />
        <Stat
          label="Total orders"
          value={isLoading ? "—" : data?.total_orders || 0}
          note="All time"
          icon={ShoppingCart}
          tone="blue"
        />
        <Stat
          label="Active products"
          value={isLoading ? "—" : data?.total_products || 0}
          note="In your catalog"
          icon={Package}
          tone="green"
        />
        <Stat
          label="Low stock"
          value={isLoading ? "—" : data?.low_stock?.length || 0}
          note="5 units or fewer"
          icon={Boxes}
          tone="orange"
        />
      </div>
      <div className="panel-grid">
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Recent orders</h2>
              <p>Your latest customer activity</p>
            </div>
            <NavLink to="/orders" className="text-link">
              View all
            </NavLink>
          </div>
          <OrderTable rows={data?.recent_orders || []} loading={isLoading} />
        </section>
        <section className="panel">
          <div className="panel-head">
            <div>
              <h2>Inventory alerts</h2>
              <p>Products that need attention</p>
            </div>
            <NavLink to="/inventory" className="text-link">
              View inventory
            </NavLink>
          </div>
          <div className="alert-list">
            {data?.low_stock?.length ? (
              data.low_stock.map((x: any) => (
                <div className="alert-row" key={x.id}>
                  <span className="product-dot">
                    <Package size={16} />
                  </span>
                  <div>
                    <b>{x.name}</b>
                    <small>SKU inventory</small>
                  </div>
                  <span className="stock-warning">{x.quantity} left</span>
                </div>
              ))
            ) : (
              <div className="empty">
                No low stock products. You’re all set.
              </div>
            )}
          </div>
        </section>
      </div>
      <div className="note-banner">
        <div>
          <b>StockFlow workspace</b>
          <p>
            Inventory changes and customer orders are synchronized through the
            API.
          </p>
        </div>
        <span className="live-dot">● Live</span>
      </div>
    </>
  );
}
function OrderTable({ rows, loading }: { rows: Order[]; loading: boolean }) {
  return (
    <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th>ORDER</th>
            <th>CUSTOMER</th>
            <th>STATUS</th>
            <th>AMOUNT (THB)</th>
          </tr>
        </thead>
        <tbody>
          {loading ? (
            <tr>
              <td colSpan={4}>Loading orders…</td>
            </tr>
          ) : rows.length ? (
            rows.map((o) => (
              <tr key={o.id}>
                <td className="id-cell"><NavLink className="text-link" to={`/orders/${o.id}`}>#{String(o.id).padStart(5, "0")}</NavLink></td>
                <td>{o.customer_name}</td>
                <td>
                  <Status value={o.status} />
                </td>
                <td className="amount">{formatCurrency(o.total)}</td>
              </tr>
            ))
          ) : (
            <tr>
              <td colSpan={4} className="empty">
                No orders yet
              </td>
            </tr>
          )}
        </tbody>
      </table>
    </div>
  );
}
function Products() {
  const queryClient = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<Product | null>(null);
  const [includeInactive, setIncludeInactive] = useState(false);
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const { data: productPage, isLoading, error: productError } = useQuery({
    queryKey: ["products", search, page, includeInactive],
    queryFn: async () => {
      const response = await api.get("/products", { params: { q: search, page, limit: 10, include_inactive: includeInactive } });
      return { rows: response.data as Product[], total: Number(response.headers["x-total-count"] || 0) };
    },
  });
  const createProduct = useMutation({
    mutationFn: async (form: FormData) => api.post("/products", Object.fromEntries(form.entries())),
    onSuccess: async () => { setPage(1); await queryClient.invalidateQueries({ queryKey: ["products"] }); await queryClient.invalidateQueries({ queryKey: ["dashboard"] }); setShowForm(false); },
  });
  const saveProduct = useMutation({
    mutationFn: async (form: FormData) => {
      if (!editing) return;
      return api.patch(`/products/${editing.id}`, {
        name: form.get("name"), sku: form.get("sku"), category: form.get("category"),
        description: form.get("description"), price: form.get("price"), initial_stock: 0,
        is_active: form.get("is_active") === "on",
      });
    },
    onSuccess: async () => { setEditing(null); await queryClient.invalidateQueries({ queryKey: ["products"] }); await queryClient.invalidateQueries({ queryKey: ["dashboard"] }); },
  });
  const setProductActive = useMutation({
    mutationFn: async ({ product, active }: { product: Product; active: boolean }) => api.patch(`/products/${product.id}`, {
      name: product.name, sku: product.sku, category: product.category, description: product.description || "",
      price: product.price, initial_stock: 0, is_active: active,
    }),
    onSuccess: async () => { await queryClient.invalidateQueries({ queryKey: ["products"] }); await queryClient.invalidateQueries({ queryKey: ["dashboard"] }); },
  });
  const data = productPage?.rows ?? [];
  return (
    <>
      <Heading
        title="Products"
        subtitle="Manage your product catalog and pricing."
        action={
          <button
            className="primary"
            onClick={() => setShowForm(!showForm)}
          >
            ＋ Add product
          </button>
        }
      />
      {showForm && <form className="panel inline-form" onSubmit={e => { e.preventDefault(); createProduct.mutate(new FormData(e.currentTarget)); }}>
        <label>Product name<input name="name" required maxLength={200}/></label><label>SKU<input name="sku" required maxLength={64}/></label><label>Category<input name="category" defaultValue="General"/></label><label>Price (THB)<input name="price" type="number" min="0" step="0.01" required/></label><label>Starting stock<input name="initial_stock" type="number" min="0" step="1" defaultValue="0" required/></label><button className="primary" disabled={createProduct.isPending}>Create product</button>{createProduct.isError&&<span className="error">Could not create product. Check SKU uniqueness and admin access.</span>}
      </form>}
      {editing && <form className="panel inline-form" onSubmit={e=>{e.preventDefault();saveProduct.mutate(new FormData(e.currentTarget))}}><h2>Edit product #{editing.id}</h2><label>Product name<input name="name" defaultValue={editing.name} required maxLength={200}/></label><label>SKU<input name="sku" defaultValue={editing.sku} required maxLength={64}/></label><label>Category<input name="category" defaultValue={editing.category}/></label><label>Description<input name="description" defaultValue={editing.description || ""}/></label><label>Price (THB)<input name="price" type="number" min="0" step="0.01" defaultValue={editing.price} required/></label><label><input type="checkbox" name="is_active" defaultChecked={editing.is_active !== false}/> Active</label><button className="primary" disabled={saveProduct.isPending}>Save changes</button><button type="button" className="secondary" onClick={()=>setEditing(null)}>Discard</button>{saveProduct.isError&&<span className="error">Could not save product. Check SKU uniqueness and admin access.</span>}</form>}
      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>All products</h2>
            <p>{productPage?.total ?? 0} products in catalog</p>
          </div>
          <input className="table-search" aria-label="Search products" placeholder="Search by name or SKU" value={search} onChange={e=>{setPage(1);setSearch(e.target.value)}}/>
          <label className="inline-check"><input type="checkbox" checked={includeInactive} onChange={e=>{setPage(1);setIncludeInactive(e.target.checked)}}/> Include inactive</label>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>PRODUCT ID</th>
                <th>PRODUCT</th>
                <th>SKU</th>
                <th>CATEGORY</th>
                <th>PRICE (THB)</th>
                <th>STOCK</th>
                <th>STATUS</th>
                <th>ACTIONS</th>
              </tr>
            </thead>
            <tbody>
              {isLoading ? (
                <tr>
                  <td colSpan={8}>Loading…</td>
                </tr>
              ) : data.length ? (
                data.map((p) => (
                  <tr key={p.id}>
                    <td className="id-cell">{p.id}</td>
                    <td>
                      <b>{p.name}</b>
                    </td>
                    <td>{p.sku}</td>
                    <td>{p.category}</td>
                    <td className="amount">{formatCurrency(p.price)}</td>
                    <td>{p.stock}</td>
                    <td><Status value={p.is_active === false ? "INACTIVE" : "ACTIVE"}/></td>
                    <td><div className="action-row"><button className="secondary" onClick={()=>{setShowForm(false);setEditing(p)}}>Edit</button><button className="secondary" disabled={setProductActive.isPending} onClick={()=>setProductActive.mutate({product:p,active:p.is_active===false})}>{p.is_active===false?"Activate":"Deactivate"}</button></div></td>
                  </tr>
                ))
              ) : <tr><td colSpan={8} className="empty">No products match this search.</td></tr>}
            </tbody>
          </table>
        </div>
        {productError&&<p className="error">Could not load products. Including inactive products requires administrator access.</p>}
        <Pagination page={page} limit={10} total={productPage?.total ?? 0} onPageChange={setPage}/>
      </section>
    </>
  );
}
type SearchOption = { value: string; label: string };
function SearchableSelect({ options, value, onChange, name, placeholder, required = false, disabled = false }: { options: SearchOption[]; value: string; onChange: (value: string) => void; name?: string; placeholder: string; required?: boolean; disabled?: boolean }) {
  const [open, setOpen] = useState(false);
  const [search, setSearch] = useState("");
  const inputRef = useRef<HTMLInputElement>(null);
  const selected = options.find(option => option.value === value);
  const matches = options.filter(option => option.label.toLowerCase().includes(search.toLowerCase())).slice(0, 50);
  function choose(option: SearchOption) {
    onChange(option.value);
    setSearch("");
    setOpen(false);
    inputRef.current?.setCustomValidity("");
  }
  return <div className="searchable-select">
    <input ref={inputRef} role="combobox" aria-autocomplete="list" aria-expanded={open} aria-label={placeholder} placeholder={placeholder} value={open ? search : selected?.label ?? ""} required={required && !value} disabled={disabled} onFocus={()=>{setSearch("");setOpen(true)}} onBlur={()=>setTimeout(()=>setOpen(false),120)} onChange={event=>{setSearch(event.target.value);onChange("");inputRef.current?.setCustomValidity(event.target.value ? "Choose an option from the list" : "")}} onKeyDown={event=>{if(event.key==="Enter"&&open&&matches[0]){event.preventDefault();choose(matches[0])}if(event.key==="Escape")setOpen(false)}} />
    {name&&<input type="hidden" name={name} value={value}/>}
    {open&&<div className="searchable-options" role="listbox">{matches.length?matches.map(option=><button type="button" role="option" key={option.value} onMouseDown={event=>event.preventDefault()} onClick={()=>choose(option)}>{option.label}</button>):<span className="searchable-empty">No matching options</span>}</div>}
  </div>;
}

function InventoryProductSelect({ products }: { products: any[] }) {
  const [value, setValue] = useState("");
  const options = products.map(product => ({ value: String(product.product_id), label: `#${product.product_id} · ${product.name} · ${product.sku}` }));
  return <SearchableSelect name="product_id" value={value} onChange={setValue} options={options} placeholder="Search products" required/>;
}

function InventoryPage() {
  const queryClient = useQueryClient();
  const { data = [], isLoading } = useQuery<any[]>({
    queryKey: ["inventory"],
    queryFn: async () => (await api.get("/inventory")).data,
  });
  const { data: movements = [] } = useQuery<any[]>({ queryKey: ["movements"], queryFn: async () => (await api.get("/inventory/movements", { params: { limit: 20 } })).data });
  const receiveStock = useMutation({
    mutationFn: async (form: FormData) => api.post("/inventory/receive", Object.fromEntries(form.entries())),
    onSuccess: async () => { await queryClient.invalidateQueries({ queryKey: ["inventory"] }); await queryClient.invalidateQueries({ queryKey: ["movements"] }); await queryClient.invalidateQueries({ queryKey: ["dashboard"] }); },
  });
  const adjustStock = useMutation({
    mutationFn: async (form: FormData) => api.post("/inventory/adjust", Object.fromEntries(form.entries())),
    onSuccess: async () => { await queryClient.invalidateQueries({ queryKey: ["inventory"] }); await queryClient.invalidateQueries({ queryKey: ["movements"] }); await queryClient.invalidateQueries({ queryKey: ["dashboard"] }); },
  });
  return (
    <>
      <Heading
        title="Inventory"
        subtitle="Monitor stock levels across your catalog."
        action={<div className="stock-actions"><form className="stock-form" onSubmit={e=>{e.preventDefault();receiveStock.mutate(new FormData(e.currentTarget));e.currentTarget.reset()}}><InventoryProductSelect products={data}/><input name="quantity" type="number" min="1" placeholder="Qty to receive" required/><button className="primary" disabled={receiveStock.isPending}>Receive</button></form><form className="stock-form" onSubmit={e=>{e.preventDefault();adjustStock.mutate(new FormData(e.currentTarget));e.currentTarget.reset()}}><InventoryProductSelect products={data}/><input name="quantity" type="number" min="1" placeholder="Qty to remove" required/><button className="secondary" disabled={adjustStock.isPending}>Adjust</button></form></div>}
      />
      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>Stock on hand</h2>
            <p>Quantity is updated atomically as orders are placed.</p>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>PRODUCT ID</th>
                <th>PRODUCT</th>
                <th>SKU</th>
                <th>AVAILABLE</th>
                <th>HEALTH</th>
              </tr>
            </thead>
            <tbody>
              {isLoading ? (
                <tr>
                  <td colSpan={5}>Loading…</td>
                </tr>
              ) : data.length ? (
                data.map((p) => (
                  <tr key={p.product_id}>
                    <td className="id-cell">{p.product_id}</td>
                    <td>
                      <b>{p.name}</b>
                    </td>
                    <td>{p.sku}</td>
                    <td>{p.quantity}</td>
                    <td>
                      <span
                        className={`stock-pill ${p.quantity <= 5 ? "warning" : ""}`}
                      >
                        {p.quantity <= 5 ? "Low stock" : "In stock"}
                      </span>
                    </td>
                  </tr>
                ))
              ) : <tr><td colSpan={5} className="empty">No inventory records.</td></tr>}
            </tbody>
          </table>
        </div>
      </section>
      <section className="panel movement-panel"><div className="panel-head"><div><h2>Recent stock movements</h2><p>Receipts, adjustments, orders, and cancellations</p></div></div><div className="table-wrap"><table><thead><tr><th>PRODUCT ID</th><th>CHANGE</th><th>REASON</th><th>ORDER</th><th>DATE</th></tr></thead><tbody>{movements.length ? movements.map((move:any)=><tr key={move.id}><td>{move.product_id}</td><td className={move.delta>0?"positive":"negative"}>{move.delta>0?`+${move.delta}`:move.delta}</td><td>{move.reason}</td><td>{move.order_id ? `#${move.order_id}` : "—"}</td><td>{new Date(move.created_at).toLocaleString()}</td></tr>) : <tr><td colSpan={5} className="empty">No stock movements yet</td></tr>}</tbody></table></div></section>
    </>
  );
}
function Orders() {
  const queryClient = useQueryClient();
  const [showForm, setShowForm] = useState(false);
  const [customer, setCustomer] = useState("");
  const [lines, setLines] = useState([{ product_id: 0, quantity: 1 }]);
  const [page, setPage] = useState(1);
  const { data: orderPage, isLoading } = useQuery({
    queryKey: ["orders", page],
    queryFn: async () => {
      const response = await api.get("/orders", { params: { page, limit: 10 } });
      return { rows: response.data as Order[], total: Number(response.headers["x-total-count"] || 0) };
    },
  });
  const { data: products = [] } = useQuery<Product[]>({ queryKey: ["products", "order-form"], queryFn: async () => (await api.get("/products", { params: { limit: 100 } })).data });
  const createOrder = useMutation({
    mutationFn: async () => api.post("/orders", { customer_name: customer, items: lines }, { headers: { "Idempotency-Key": crypto.randomUUID() } }),
    onSuccess: async () => { setCustomer(""); setLines([{ product_id: 0, quantity: 1 }]); setPage(1); setShowForm(false); await queryClient.invalidateQueries({ queryKey: ["orders"] }); await queryClient.invalidateQueries({ queryKey: ["inventory"] }); await queryClient.invalidateQueries({ queryKey: ["dashboard"] }); },
  });
  const data = orderPage?.rows ?? [];
  return (
    <>
      <Heading title="Orders" subtitle="Track order status and fulfillment." action={<button className="primary" onClick={()=>setShowForm(!showForm)}>+ Create order</button>} />
      {showForm && <form className="panel inline-form order-form" onSubmit={e=>{e.preventDefault();createOrder.mutate()}}><label>Customer name<input value={customer} onChange={e=>setCustomer(e.target.value)} required maxLength={160}/></label>{lines.map((line,index)=><div className="order-line" key={index}><label>Product<SearchableSelect value={line.product_id?String(line.product_id):""} onChange={value=>setLines(lines.map((item,i)=>i===index?{...item,product_id:Number(value)}:item))} options={products.map(p=>({value:String(p.id),label:`#${p.id} · ${p.name} · ${p.sku} · ${p.stock} available`}))} placeholder="Type a product name, SKU, or ID" required/></label><label>Quantity<input type="number" min="1" value={line.quantity} onChange={e=>setLines(lines.map((item,i)=>i===index?{...item,quantity:Number(e.target.value)}:item))}/></label>{lines.length>1&&<button type="button" className="secondary" onClick={()=>setLines(lines.filter((_,i)=>i!==index))}>Remove</button>}</div>)}<button type="button" className="secondary" onClick={()=>setLines([...lines,{product_id:0,quantity:1}])}>+ Add item</button><button className="primary" disabled={createOrder.isPending}>Place order</button>{createOrder.isError&&<span className="error">Order failed. Verify stock and try again with a new request.</span>}</form>}
      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>All orders</h2>
            <p>{orderPage?.total ?? 0} orders · 10 per page</p>
          </div>
        </div>
        <OrderTable rows={data} loading={isLoading} />
        <Pagination page={page} limit={10} total={orderPage?.total ?? 0} onPageChange={setPage}/>
      </section>
    </>
  );
}
function OrderDetails() {
  const { orderId } = useParams();
  const queryClient = useQueryClient();
  const { data, isLoading, error } = useQuery({ queryKey: ["order", orderId], queryFn: async () => (await api.get(`/orders/${orderId}`)).data });
  const transition = useMutation({ mutationFn: async (action: string) => api.post(`/orders/${orderId}/${action}`), onSuccess: async () => { await queryClient.invalidateQueries({ queryKey: ["order", orderId] }); await queryClient.invalidateQueries({ queryKey: ["orders"] }); await queryClient.invalidateQueries({ queryKey: ["inventory"] }); } });
  if (isLoading) return <div className="panel empty">Loading order...</div>;
  if (error || !data) return <div className="error">Order could not be loaded.</div>;
  return <><Heading title={`Order #${String(data.id).padStart(5,"0")}`} subtitle={`Customer: ${data.customer_name}`} action={<NavLink className="secondary" to="/orders">Back to orders</NavLink>}/><section className="panel"><div className="panel-head"><div><h2>Order summary</h2><p>Status: <Status value={data.status}/></p></div><div className="action-row">{data.status === "PENDING" && <button className="secondary" onClick={()=>transition.mutate("confirm")}>Confirm</button>}{["PENDING","CONFIRMED"].includes(data.status)&&<button className="secondary" onClick={()=>transition.mutate("cancel")}>Cancel order</button>}</div></div><div className="table-wrap"><table><thead><tr><th>PRODUCT</th><th>SKU</th><th>QUANTITY</th><th>UNIT PRICE (THB)</th><th>LINE TOTAL (THB)</th></tr></thead><tbody>{data.items.map((item:any)=><tr key={item.product_id}><td><b>{item.name}</b></td><td>{item.sku}</td><td>{item.quantity}</td><td>{formatCurrency(item.unit_price)}</td><td className="amount">{formatCurrency(Number(item.unit_price)*item.quantity)}</td></tr>)}</tbody><tfoot><tr><td colSpan={4}>Order total (THB)</td><td className="amount">{formatCurrency(data.total)}</td></tr></tfoot></table></div>{transition.isError&&<div className="error">That order transition is not allowed.</div>}</section></>;
}
function Payments() {
  const queryClient = useQueryClient();
  const [paymentError, setPaymentError] = useState("");
  const [selectedOrder, setSelectedOrder] = useState("");
  const { data: orderRows = [], isLoading: ordersLoading } = useQuery<Order[]>({
    queryKey: ["payable-orders"],
    queryFn: async () => (await api.get("/orders", { params: { limit: 100 } })).data,
  });
  const payableOrders = orderRows.filter((order) => ["PENDING", "CONFIRMED"].includes(order.status));
  const { data = [], isLoading } = useQuery<any[]>({
    queryKey: ["payments"],
    queryFn: async () => (await api.get("/payments")).data,
  });
  const submitPayment = useMutation({
    mutationFn: async (form: FormData) => api.post("/payments", { order_id: Number(form.get("order_id")), success: form.get("success") === "timeout" ? true : form.get("success") === "true", timeout: form.get("success") === "timeout" }, { headers: { "Idempotency-Key": crypto.randomUUID() } }),
    onSuccess: async () => { setPaymentError(""); setSelectedOrder(""); await queryClient.invalidateQueries({ queryKey: ["payments"] }); await queryClient.invalidateQueries({ queryKey: ["orders"] }); await queryClient.invalidateQueries({ queryKey: ["payable-orders"] }); await queryClient.invalidateQueries({ queryKey: ["dashboard"] }); },
    onError: () => setPaymentError("Payment could not be processed. Check that the order is still payable."),
  });
  const reconcile = useMutation({
    mutationFn: async ({ id, success }: { id: number; success: boolean }) => api.post(`/payments/${id}/reconcile`, { success }),
    onSuccess: async () => { await queryClient.invalidateQueries({ queryKey: ["payments"] }); await queryClient.invalidateQueries({ queryKey: ["orders"] }); await queryClient.invalidateQueries({ queryKey: ["payable-orders"] }); await queryClient.invalidateQueries({ queryKey: ["dashboard"] }); },
  });
  return (
    <>
      <Heading title="Payments" subtitle="Review simulated payment attempts." />
      <form className="panel inline-form payment-form" onSubmit={e=>{e.preventDefault();submitPayment.mutate(new FormData(e.currentTarget));e.currentTarget.reset()}}><label>Order to pay<SearchableSelect name="order_id" value={selectedOrder} onChange={setSelectedOrder} options={payableOrders.map(order=>({value:String(order.id),label:`#${String(order.id).padStart(5,"0")} · ${order.customer_name} · ${formatCurrency(order.total)}`}))} placeholder={ordersLoading?"Loading orders...":payableOrders.length?"Search by ID or customer":"No payable orders"} required disabled={ordersLoading||payableOrders.length===0}/></label><label>Simulation result<select name="success"><option value="true">Success</option><option value="false">Failure</option><option value="timeout">Timeout (reconcile later)</option></select></label><button className="primary" disabled={submitPayment.isPending||payableOrders.length===0}>Process payment</button>{paymentError&&<span className="error">{paymentError}</span>}</form>
      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>Payment history</h2>
            <p>Successful, failed, and pending attempts</p>
          </div>
        </div>
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th>PAYMENT</th>
                <th>ORDER</th>
                <th>STATUS</th>
                <th>AMOUNT (THB)</th>
                <th>DATE</th>
                <th>ACTION</th>
              </tr>
            </thead>
            <tbody>
              {isLoading ? (
                <tr>
                  <td colSpan={6}>Loading…</td>
                </tr>
              ) : data.length ? (
                data.map((p) => (
                  <tr key={p.id}>
                    <td>PAY-{String(p.id).padStart(5, "0")}</td>
                    <td>#{p.order_id}</td>
                    <td>
                      <Status value={p.status} />
                    </td>
                    <td className="amount">{formatCurrency(p.amount)}</td>
                    <td>{new Date(p.created_at).toLocaleDateString()}</td>
                    <td>{p.status === "PENDING" ? <div className="action-row"><button className="secondary" disabled={reconcile.isPending} onClick={()=>reconcile.mutate({id:p.id,success:true})}>Reconcile success</button><button className="secondary" disabled={reconcile.isPending} onClick={()=>reconcile.mutate({id:p.id,success:false})}>Reconcile failure</button></div> : p.gateway_result ? `Gateway: ${p.gateway_result}` : "—"}</td>
                  </tr>
                ))
              ) : <tr><td colSpan={6} className="empty">No payments yet</td></tr>}
            </tbody>
          </table>
        </div>
        {reconcile.isError&&<p className="error">Payment reconciliation failed. Refresh and verify its current status.</p>}
      </section>
    </>
  );
}
function UsersPage() {
  const {
    data = [],
    isLoading,
    error,
  } = useQuery<any[]>({
    queryKey: ["users"],
    queryFn: async () => (await api.get("/users")).data,
  });
  return (
    <>
      <Heading
        title="User management"
        subtitle="Review accounts and workspace roles."
      />
      <section className="panel">
        <div className="panel-head">
          <div>
            <h2>Workspace users</h2>
            <p>
              Public registrations receive the staff role. Administrators are provisioned by an operator.
            </p>
          </div>
        </div>
        {error ? (
          <div className="error">Admin access is required to view users.</div>
        ) : (
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>NAME</th>
                  <th>EMAIL</th>
                  <th>ROLE</th>
                  <th>STATUS</th>
                </tr>
              </thead>
              <tbody>
                {isLoading ? (
                  <tr>
                    <td colSpan={4}>Loading…</td>
                  </tr>
                ) : (
                  data.map((u) => (
                    <tr key={u.id}>
                      <td>
                        <b>{u.full_name}</b>
                      </td>
                      <td>{u.email}</td>
                      <td>
                        <Status value={u.role} />
                      </td>
                      <td>{u.is_active ? "Active" : "Inactive"}</td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}

export default App;
