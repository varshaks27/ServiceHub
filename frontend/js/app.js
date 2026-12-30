import { api, ApiError } from "./api.js";
import { startWithPublicRoute } from "./startup.mjs";

const pages = [...document.querySelectorAll("[data-page]")];
const toast = document.querySelector("#toast");
const mainNav = document.querySelector(".main-nav");
const inrFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
});
let currentUser = null;
let categories = [];
let currentProvider = null;
let providerServices = [];
let toastTimer = null;
let authStatusResolved = false;
let authStatusError = null;
let authDependentRoutePending = false;
let authRequestVersion = 0;

const escapeHtml = (value) =>
  String(value ?? "").replace(/[&<>"']/g, (character) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[character]);

function formatPrice(value) {
  const amount = Number(value);
  return Number.isFinite(amount) ? inrFormatter.format(amount) : "Price unavailable";
}

function showToast(message, isError = false) {
  toast.textContent = message;
  toast.classList.toggle("is-error", isError);
  toast.hidden = false;
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => {
    toast.hidden = true;
  }, 4200);
}

function showMessage(element, message, isError = false) {
  element.textContent = message;
  element.classList.toggle("is-error", isError);
  element.classList.toggle("is-success", !isError);
  element.hidden = false;
}

function showFormError(element, error) {
  const fieldErrors = error instanceof ApiError && error.errors
    ? Object.entries(error.errors).map(([field, message]) => `${field}: ${message}`)
    : [];
  element.textContent = [error.message, ...fieldErrors].join(" ");
  element.hidden = false;
}

function activatePage(name) {
  pages.forEach((page) => {
    const active = page.dataset.page === name;
    page.classList.toggle("is-active", active);
    page.hidden = !active;
  });
  document.querySelectorAll(".main-nav a").forEach((link) => {
    link.classList.toggle("is-current", link.dataset.nav === name);
  });
  mainNav.classList.remove("is-open");
  document.querySelector("#menuToggle").setAttribute("aria-expanded", "false");
}

function updateHeader() {
  document.querySelectorAll("[data-role-nav]").forEach((link) => {
    link.hidden = !currentUser || currentUser.role !== link.dataset.roleNav;
  });
  const signInLink = document.querySelector("#signInLink");
  const logoutButton = document.querySelector("#logoutButton");
  const headerUser = document.querySelector("#headerUser");
  signInLink.hidden = Boolean(currentUser);
  logoutButton.hidden = !currentUser;
  headerUser.hidden = !currentUser;
  headerUser.textContent = currentUser ? currentUser.full_name : "";
  document.querySelector("#themeToggle").textContent =
    document.documentElement.dataset.theme === "dark" ? "Light mode" : "Dark mode";
}

function roleHome(user) {
  if (user?.role === "provider") return "provider/dashboard";
  if (user?.role === "admin") return "admin/dashboard";
  if (user?.role === "customer") return "customer/dashboard";
  return "services";
}

function go(route) {
  const destination = `#${route}`;
  if (window.location.hash === destination) {
    renderRoute();
  } else {
    window.location.hash = destination;
  }
}

function categoryOptions(selected = "") {
  return categories.map((category) => (
    `<option value="${category.id}" ${String(category.id) === String(selected) ? "selected" : ""}>${escapeHtml(category.name)}</option>`
  )).join("");
}

function catalogErrorMessage(error, resource) {
  if (error instanceof ApiError && error.status === 0) {
    return `Could not reach ${resource.toLowerCase()} right now. Please check your connection and retry.`;
  }
  if (error instanceof ApiError && error.status >= 500) {
    return `${resource} are temporarily unavailable. Please try again.`;
  }
  return error.message;
}

async function loadCategories() {
  try {
    const result = await api("/categories");
    categories = result.data.categories;
    const filter = document.querySelector("#categoryFilter");
    const currentFilter = filter.value;
    filter.innerHTML = `<option value="">All categories</option>${categoryOptions(currentFilter)}`;
    const providerSelect = document.querySelector("#providerCategorySelect");
    providerSelect.innerHTML = `<option value="">Choose a category</option>${categoryOptions(providerSelect.value)}`;
    renderHomeCategories();
  } catch (error) {
    renderHomeCategories({ error });
    throw error;
  }
}

function renderHomeCategories({ error = null, loading = false } = {}) {
  const container = document.querySelector("#homeCategories");
  if (error) {
    container.innerHTML = `
      <div class="home-empty">
        <span aria-hidden="true">!</span>
        <strong>Categories could not be loaded</strong>
        <p>${escapeHtml(catalogErrorMessage(error, "Categories"))}</p>
        <button class="button button-quiet small-action" type="button" data-retry-categories>Retry categories</button>
      </div>`;
  } else if (loading) {
    container.innerHTML = `<div class="home-empty"><span aria-hidden="true">⌂</span><strong>Loading categories...</strong></div>`;
  } else {
    const icons = ["⌂", "⚡", "◉", "✦", "▤", "⌁", "❄", "✚"];
    container.innerHTML = categories.length
      ? categories.map((category, index) =>
        `<button class="category-card" type="button" data-home-category="${category.id}"><span>${icons[index % icons.length]}</span><strong>${escapeHtml(category.name)}</strong></button>`
      ).join("")
      : `<div class="home-empty"><span aria-hidden="true">✦</span><strong>Service categories are being prepared</strong><p>Browse the directory again soon for new local specialties.</p></div>`;
  }
}

function renderFeaturedServices(services = [], error = null, loading = false) {
  const container = document.querySelector("#featuredServices");
  if (error) {
    container.innerHTML = `
      <div class="home-empty">
        <span aria-hidden="true">!</span>
        <strong>Featured services could not be loaded</strong>
        <p>${escapeHtml(catalogErrorMessage(error, "Services"))}</p>
        <button class="button button-quiet small-action" type="button" data-retry-services>Retry services</button>
      </div>`;
  } else if (loading) {
    container.innerHTML = `<div class="home-empty"><span aria-hidden="true">⌂</span><strong>Loading featured services...</strong></div>`;
  } else {
    container.innerHTML = services.length
      ? services.slice(0, 3).map(serviceCard).join("")
      : `<div class="home-empty"><span aria-hidden="true">⌂</span><strong>Featured services will appear here</strong><p>New approved listings show up as local providers join ServiceHub.</p></div>`;
  }
}

function ratingText(provider) {
  if (!provider.review_count || provider.average_rating === null) {
    return "No reviews yet";
  }
  return `${Number(provider.average_rating).toFixed(1)} (${provider.review_count})`;
}

function serviceCard(service) {
  const initial = escapeHtml((service.provider.business_name || "S").slice(0, 1).toUpperCase());
  return `
    <article class="service-card">
      <div class="service-card-top">
        <span class="category-pill">${escapeHtml(service.category.name)}</span>
        <span class="service-duration">${Number(service.duration_minutes)} min</span>
      </div>
      <h3>${escapeHtml(service.title)}</h3>
      <p class="service-card-description">${escapeHtml(service.description)}</p>
      <div class="provider-line">
        <span class="provider-avatar" aria-hidden="true">${initial}</span>
        <a class="provider-name" href="#providers/${service.provider.id}">${escapeHtml(service.provider.business_name)}</a>
        <span class="provider-rating" aria-label="Provider rating">${escapeHtml(ratingText(service.provider))}</span>
      </div>
      <div class="service-card-footer">
        <div><span class="service-price">${escapeHtml(formatPrice(service.price))}</span><span class="service-duration"> / service</span></div>
        <a class="text-link" href="#services/${service.id}">View details →</a>
      </div>
    </article>`;
}

function statusPill(status) {
  return `<span class="status-pill is-${escapeHtml(status)}">${escapeHtml(status)}</span>`;
}

function reviewMarkup(review) {
  return `<article class="review-card"><div class="review-stars" aria-label="${Number(review.rating)} out of 5 stars">${"★".repeat(Number(review.rating))}${"☆".repeat(5 - Number(review.rating))}</div><p>${escapeHtml(review.comment || "Customer rated this service.")}</p><strong>${escapeHtml(review.customer_name)}</strong><span>${escapeHtml(review.created_at?.slice(0, 10) || "")}</span></article>`;
}

function bookingMarkup(booking, role = "customer") {
  const date = new Date(booking.scheduled_at);
  const serviceTitle = role === "admin"
    ? escapeHtml(booking.service.title)
    : `<a href="#${role === "customer" ? `customer/booking/${booking.id}` : `provider/booking/${booking.id}`}">${escapeHtml(booking.service.title)}</a>`;
  const actions = role === "customer"
    ? `${["pending", "accepted"].includes(booking.status) ? `<button class="button button-quiet small-action is-danger" data-action="cancel-booking" data-id="${booking.id}" type="button">Cancel booking</button>` : ""}${booking.status === "completed" && !booking.review ? `<a class="button button-primary small-action" href="#customer/reviews">Leave a review</a>` : ""}`
    : booking.status === "pending"
      ? `<button class="button button-primary small-action" data-action="booking-status" data-status="accepted" data-id="${booking.id}" type="button">Accept</button><button class="button button-quiet small-action is-danger" data-action="booking-status" data-status="rejected" data-id="${booking.id}" type="button">Decline</button>`
      : booking.status === "accepted"
        ? date <= new Date()
          ? `<button class="button button-primary small-action" data-action="booking-status" data-status="completed" data-id="${booking.id}" type="button">Mark completed</button>`
          : `<span class="field-hint">Available to complete after the scheduled time</span>`
        : "";
  return `<article class="booking-card"><div class="booking-main"><span class="category-pill">${escapeHtml(booking.service.category)}</span><h3>${serviceTitle}</h3><p>${escapeHtml(booking.provider.business_name)} · ${date.toLocaleString()}</p>${booking.customer_notes ? `<p class="booking-notes">${escapeHtml(booking.customer_notes)}</p>` : ""}</div><div class="booking-side">${statusPill(booking.status)}<strong>${escapeHtml(formatPrice(booking.total_price))}</strong><div class="button-row">${actions}</div></div></article>`;
}

async function renderServices() {
  const loading = document.querySelector("#servicesLoading");
  const empty = document.querySelector("#servicesEmpty");
  const errorBox = document.querySelector("#servicesError");
  const results = document.querySelector("#serviceResults");
  loading.hidden = false;
  empty.hidden = true;
  errorBox.hidden = true;
  results.innerHTML = "";

  const search = document.querySelector("#searchInput").value.trim();
  const categoryId = document.querySelector("#categoryFilter").value;
  const params = new URLSearchParams();
  if (search) params.set("q", search);
  if (categoryId) params.set("category_id", categoryId);
  if (!search && !categoryId) {
    renderFeaturedServices([], null, true);
  }

  try {
    const response = await api(`/services${params.size ? `?${params}` : ""}`);
    const services = response.data.services;
    document.querySelector("#serviceCount").textContent =
      `${services.length} ${services.length === 1 ? "service" : "services"} found`;
    results.innerHTML = services.map(serviceCard).join("");
    empty.hidden = services.length !== 0;
    if (!search && !categoryId) {
      renderFeaturedServices(services);
      await renderHomeReviews();
    }
  } catch (error) {
    document.querySelector("#serviceCount").textContent = "";
    errorBox.innerHTML = `
      <span>${escapeHtml(catalogErrorMessage(error, "Services"))}</span>
      <button class="button button-quiet small-action" type="button" data-retry-services>Retry services</button>`;
    errorBox.hidden = false;
    if (!search && !categoryId) {
      renderFeaturedServices([], error);
    }
  } finally {
    loading.hidden = true;
  }

  async function renderHomeReviews() {
    const section = document.querySelector("#homeReviewsSection");
    try {
      const response = await api("/reviews");
      const reviews = response.data.reviews;
      document.querySelector("#homeReviews").innerHTML = reviews.map(reviewMarkup).join("");
      section.hidden = reviews.length === 0;
    } catch (error) {
      showToast(`Customer reviews could not be loaded: ${error.message}`, true);
      section.hidden = true;
    }
  }
}

async function renderServiceDetails(serviceId) {
  const container = document.querySelector("#serviceDetailContent");
  container.innerHTML = `<p class="state-message">Loading service details...</p>`;
  const response = await api(`/services/${encodeURIComponent(serviceId)}`);
  const service = response.data.service;
  const provider = service.provider;
  const initial = escapeHtml((provider.business_name || "S").slice(0, 1).toUpperCase());
  container.innerHTML = `
    <div class="detail-layout">
      <article class="detail-card">
        <span class="category-pill">${escapeHtml(service.category.name)}</span>
        <h1>${escapeHtml(service.title)}</h1>
        <p class="detail-description">${escapeHtml(service.description)}</p>
        <a class="provider-detail-link" href="#providers/${provider.id}">
          <span class="provider-avatar" aria-hidden="true">${initial}</span>
          <span><strong>${escapeHtml(provider.business_name)}</strong><span>${Number(provider.experience_years)} years experience · ${escapeHtml(ratingText(provider))}</span></span>
          <span class="text-link">Provider profile →</span>
        </a>
        <p class="muted">Provided by ${escapeHtml(provider.name)}</p>
      </article>
      <aside class="detail-side-card">
        <p class="eyebrow">Service details</p>
        <p class="detail-price">${escapeHtml(formatPrice(service.price))}</p>
        <div class="detail-meta">
          <span>Duration: ${Number(service.duration_minutes)} minutes</span>
          <span>Category: ${escapeHtml(service.category.name)}</span>
          <span>${escapeHtml(ratingText(provider))}</span>
        </div>
        <a class="button button-primary button-wide" href="#book/${service.id}">Book this service</a>
      </aside>
    </div>
    ${service.reviews?.length ? `<section class="home-section"><div class="section-heading"><div><p class="eyebrow">Real customer feedback</p><h2>Reviews for this provider</h2></div></div><div class="review-grid">${service.reviews.slice(0, 6).map(reviewMarkup).join("")}</div></section>` : ""}`;
}

async function renderPublicProvider(providerId) {
  const container = document.querySelector("#publicProviderContent");
  container.innerHTML = `<p class="state-message">Loading provider profile...</p>`;
  const response = await api(`/providers/${encodeURIComponent(providerId)}`);
  const provider = response.data.provider;
  const initial = escapeHtml((provider.business_name || "S").slice(0, 1).toUpperCase());
  container.innerHTML = `
    <article class="public-provider-card">
      <div class="public-provider-header">
        <span class="provider-avatar" aria-hidden="true">${initial}</span>
        <div>
          <p class="eyebrow">Local service provider</p>
          <h1>${escapeHtml(provider.business_name)}</h1>
          <span class="muted">Provided by ${escapeHtml(provider.name)}</span>
        </div>
      </div>
      <div class="provider-facts">
        <span class="provider-fact">${Number(provider.experience_years)} years experience</span>
        <span class="provider-fact">${escapeHtml(ratingText(provider))}</span>
      </div>
      <p class="public-provider-copy">${escapeHtml(provider.description)}</p>
    </article>
    ${provider.reviews?.length ? `<section class="home-section"><div class="section-heading"><div><p class="eyebrow">Customer feedback</p><h2>Reviews</h2></div></div><div class="review-grid">${provider.reviews.map(reviewMarkup).join("")}</div></section>` : ""}
    <div class="section-heading">
      <div><p class="eyebrow">Available listings</p><h2>Services from this provider</h2></div>
    </div>
    ${provider.services.length
      ? `<div class="service-grid">${provider.services.map(serviceCard).join("")}</div>`
      : `<div class="empty-state"><h3>No public services yet</h3><p>This provider has no currently available listings.</p></div>`}`;
}

async function renderCustomerDashboard() {
  const errorBox = document.querySelector("#customerDashboardError");
  errorBox.hidden = true;
  try {
    const response = await api("/customer/dashboard");
    const data = response.data;
    document.querySelector("#customerWelcome").textContent = `Welcome, ${data.user.full_name}`;
    document.querySelector("#availableServiceCount").textContent = data.available_service_count;
    document.querySelector("#customerBookingCount").textContent = data.booking_count;
    document.querySelector("#customerUpcomingCount").textContent = `${data.upcoming_booking_count} upcoming requests`;
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  }
}

async function renderProviderDashboard() {
  const errorBox = document.querySelector("#providerDashboardError");
  const notice = document.querySelector("#providerApprovalNotice");
  errorBox.hidden = true;
  notice.hidden = true;
  try {
    const response = await api("/provider/dashboard");
    const data = response.data;
    const provider = data.provider;
    document.querySelector("#providerWelcome").textContent = `Welcome, ${provider.business_name}`;
    document.querySelector("#providerServiceCount").textContent = data.service_count;
    document.querySelector("#providerPublishedCount").textContent = data.published_service_count;
    document.querySelector("#providerPendingCount").textContent = data.pending_booking_count;
    if (provider.approval_status !== "approved") {
      notice.textContent = `Your account is ${provider.approval_status}. You can prepare draft listings, but only approved providers can publish services.`;
      notice.hidden = false;
    }
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  }
}

async function renderCustomerProfile() {
  const form = document.querySelector("#customerProfileForm");
  const response = await api("/customer/profile");
  const user = response.data.user;
  form.elements.full_name.value = user.full_name;
  form.elements.email.value = user.email;
  form.elements.phone.value = user.phone;
  form.elements.address.value = user.address;
  document.querySelector("#customerProfileMessage").hidden = true;
}

function updatePublishAvailability() {
  const checkbox = document.querySelector("#serviceForm").elements.is_available;
  const approved = currentProvider?.approval_status === "approved";
  checkbox.disabled = !approved;
  if (!approved) checkbox.checked = false;
  document.querySelector("#publishHint").textContent = approved
    ? "Published services are visible to customers in the service directory."
    : "Your profile must be approved before you can publish services.";
}

function renderProviderServiceList() {
  const list = document.querySelector("#providerServicesList");
  const empty = document.querySelector("#providerServicesEmpty");
  empty.hidden = providerServices.length !== 0;
  list.innerHTML = providerServices.map((service) => `
    <article class="manage-item">
      <div>
        <span class="category-pill">${escapeHtml(service.category.name)}</span>
        <h3>${escapeHtml(service.title)}</h3>
        <p>${escapeHtml(formatPrice(service.price))} per service · ${Number(service.duration_minutes)} minutes</p>
      </div>
      <div class="manage-item-actions">
        <span class="status-pill ${service.is_available ? "is-published" : "is-draft"}">${service.is_available ? "Published" : "Draft"}</span>
        <button class="button button-quiet small-action" type="button" data-edit-service="${service.id}">Edit</button>
        <button class="button button-quiet small-action is-danger" type="button" data-delete-service="${service.id}">Delete</button>
      </div>
    </article>`).join("");
}

function resetServiceForm() {
  const form = document.querySelector("#serviceForm");
  form.reset();
  delete form.dataset.serviceId;
  document.querySelector("#serviceFormTitle").textContent = "Add a service";
  document.querySelector("#cancelServiceEdit").hidden = true;
  document.querySelector("#serviceFormMessage").hidden = true;
  updatePublishAvailability();
}

async function loadProviderManagement() {
  const errorBox = document.querySelector("#providerManageError");
  const notice = document.querySelector("#providerManageNotice");
  const loading = document.querySelector("#providerServicesLoading");
  errorBox.hidden = true;
  notice.hidden = true;
  loading.hidden = false;
  try {
    const [profileResponse, serviceResponse] = await Promise.all([
      api("/provider/profile"),
      api("/provider/services"),
      loadCategories(),
    ]);
    currentProvider = profileResponse.data.provider;
    const profileForm = document.querySelector("#providerProfileForm");
    profileForm.elements.business_name.value = currentProvider.business_name;
    profileForm.elements.description.value = currentProvider.description;
    profileForm.elements.experience_years.value = currentProvider.experience_years;
    if (currentProvider.approval_status !== "approved") {
      notice.textContent = `Approval status: ${currentProvider.approval_status}. You can save drafts, but cannot publish services yet.`;
      notice.hidden = false;
    }
    providerServices = serviceResponse.data.services;
    renderProviderServiceList();
    resetServiceForm();
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  } finally {
    loading.hidden = true;
  }
}

function dynamicShell(eyebrow, title, description, body) {
  const content = eyebrow === "Administration" ? `<div class="admin-layout">${body}</div>` : body;
  const wrappedContent = eyebrow === "Provider workspace" ? `<div class="provider-layout">${body}</div>` : content;
  document.querySelector("#dynamicPageContent").innerHTML = `
    <div class="workspace-heading"><div><p class="eyebrow">${escapeHtml(eyebrow)}</p><h1>${escapeHtml(title)}</h1><p class="muted">${escapeHtml(description)}</p></div></div>
    ${wrappedContent}`;
}

function adminNavigation() {
  return `<aside class="admin-sidebar"><strong>Workspace</strong><nav aria-label="Administration"><a href="#admin/dashboard">Overview</a><a href="#admin/providers">Provider approvals</a><a href="#admin/users">Users</a><a href="#admin/services">Services</a><a href="#admin/categories">Categories</a><a href="#admin/bookings">Bookings</a><a href="#admin/reviews">Reviews</a></nav><button class="sidebar-toggle" data-action="sidebar-toggle" type="button">Collapse</button></aside>`;
}

function providerNavigation() {
  return `<aside class="provider-sidebar"><strong>Business workspace</strong><nav aria-label="Provider navigation"><a href="#provider/dashboard">Overview</a><a href="#provider/bookings">Booking requests</a><a href="#provider/history">Booking history</a><a href="#provider/manage">Services & profile</a></nav><button class="sidebar-toggle" data-action="sidebar-toggle" type="button">Collapse</button></aside>`;
}

async function renderProviderWorkspaceOverview() {
  const response = await api("/provider/dashboard");
  const data = response.data;
  dynamicShell("Provider workspace", "Business overview", `Welcome back, ${data.provider.business_name}. Here is your current activity.`,
    `${providerNavigation()}<div class="provider-overview"><div class="dashboard-grid"><article class="dashboard-card dashboard-card-accent"><p class="eyebrow">Service listings</p><strong>${data.service_count}</strong><span>created listings</span></article><article class="dashboard-card"><p class="eyebrow">Published services</p><strong>${data.published_service_count}</strong><span>visible to customers</span></article><article class="dashboard-card"><p class="eyebrow">Booking requests</p><strong>${data.pending_booking_count}</strong><span>awaiting your response</span></article><article class="dashboard-card"><p class="eyebrow">Completed jobs</p><strong>${data.completed_booking_count}</strong><span>in your booking history</span></article></div>${data.provider.approval_status !== "approved" ? `<div class="notice notice-info">Your provider profile is ${escapeHtml(data.provider.approval_status)}. You can prepare drafts while waiting for approval.</div>` : ""}<a class="button button-primary" href="#provider/manage">Manage your services</a></div>`);
}

async function renderCustomerBookings() {
  const params = new URLSearchParams(window.location.hash.split("?")[1] || "");
  const status = params.get("status") || "";
  const period = params.get("period") || "";
  const query = params.toString();
  const response = await api(`/customer/bookings${query ? `?${query}` : ""}`);
  const items = response.data.bookings;
  dynamicShell("Customer space", "My bookings", "Review upcoming requests and your service history.",
    `<div class="filter-row"><div class="filter-controls"><label>Time period<select data-booking-period><option value="">All time</option><option value="upcoming" ${period === "upcoming" ? "selected" : ""}>Upcoming</option><option value="previous" ${period === "previous" ? "selected" : ""}>Previous</option></select></label><label>Booking status<select data-booking-filter><option value="">All statuses</option>${["pending", "accepted", "rejected", "cancelled", "completed"].map((item) => `<option ${status === item ? "selected" : ""} value="${item}">${item}</option>`).join("")}</select></label></div><a class="button button-primary" href="#services">Find a service</a></div>
     ${items.length ? `<div class="booking-list">${items.map((item) => bookingMarkup(item)).join("")}</div>` : `<div class="empty-state"><h3>No bookings found</h3><p>Your booking requests and history will appear here.</p><a class="button button-primary" href="#services">Explore services</a></div>`}`);
}

async function renderNewBooking(serviceId) {
  const response = await api(`/services/${encodeURIComponent(serviceId)}`);
  const service = response.data.service;
  const date = new Date(Date.now() + 60 * 60 * 1000);
  date.setMinutes(date.getMinutes() - date.getTimezoneOffset());
  const minimum = date.toISOString().slice(0, 16);
  dynamicShell("Booking request", "Choose a time that works", `Request ${service.title} from ${service.provider.business_name}.`,
    `<div class="detail-layout"><article class="detail-card"><span class="category-pill">${escapeHtml(service.category.name)}</span><h2>${escapeHtml(service.title)}</h2><p class="detail-description">${escapeHtml(service.description)}</p><p class="detail-price">${escapeHtml(formatPrice(service.price))}</p><p class="muted">${Number(service.duration_minutes)} minutes · Provider ${escapeHtml(ratingText(service.provider))}</p><a class="text-link" href="#providers/${service.provider.id}">View provider profile →</a></article>
      <form class="form-card form-stack" data-dynamic-form="booking" data-service-id="${service.id}"><label>Date and time<input name="scheduled_at" type="datetime-local" min="${minimum}" required></label><label>Notes for your provider<textarea name="customer_notes" maxlength="5000" rows="5" placeholder="Share access details or what you need help with"></textarea></label><p class="field-hint">The displayed price is stored with your booking request.</p><div class="form-message" data-form-message hidden></div><button class="button button-primary" type="submit">Send booking request · ${escapeHtml(formatPrice(service.price))}</button></form>
     </div>`);
}

async function renderCustomerReviewForms() {
  const response = await api("/customer/bookings");
  const completed = response.data.bookings.filter((item) => item.status === "completed");
  dynamicShell("Customer space", "Reviews", "Share feedback for services that have been completed.",
    completed.length ? `<div class="booking-list">${completed.map((item) => `<article class="booking-card"><div class="booking-main"><h3>${escapeHtml(item.service.title)}</h3><p>${escapeHtml(item.provider.business_name)} · ${new Date(item.scheduled_at).toLocaleDateString()}</p>${item.review ? `<div class="review-stars">${"★".repeat(item.review.rating)}${"☆".repeat(5 - item.review.rating)}</div><p>${escapeHtml(item.review.comment || "No written feedback.")}</p>` : `<form class="review-form form-stack" data-dynamic-form="review" data-booking-id="${item.id}"><label>Rating<select name="rating" required><option value="">Choose rating</option>${[5, 4, 3, 2, 1].map((rating) => `<option value="${rating}">${rating} stars</option>`).join("")}</select></label><label>Feedback<textarea name="comment" rows="3" maxlength="5000" placeholder="What should other customers know?"></textarea></label><div class="form-message" data-form-message hidden></div><button class="button button-primary" type="submit">Submit review</button></form>`}</div>${statusPill(item.status)}</article>`).join("")}</div>` : `<div class="empty-state"><h3>No completed bookings yet</h3><p>You can review a booking once your provider marks it complete.</p></div>`);
}

async function renderProviderBookings(route) {
  const defaultStatus = route === "provider/history" ? "completed" : "";
  const selectedStatus = new URLSearchParams(window.location.hash.split("?")[1] || "").get("status") || defaultStatus;
  const response = await api(`/provider/bookings${selectedStatus ? `?status=${encodeURIComponent(selectedStatus)}` : ""}`);
  const items = response.data.bookings;
  dynamicShell("Provider workspace", route === "provider/history" ? "Booking history" : "Booking management", "Review incoming requests and keep customers updated.",
    `${providerNavigation()}<div class="provider-booking-content"><div class="filter-row"><label>Filter by status<select data-booking-filter><option value="">All bookings</option>${["pending", "accepted", "rejected", "cancelled", "completed"].map((item) => `<option ${selectedStatus === item ? "selected" : ""} value="${item}">${item}</option>`).join("")}</select></label><a class="button button-quiet" href="#provider/history">View history</a></div>${items.length ? `<div class="booking-list">${items.map((item) => bookingMarkup(item, "provider")).join("")}</div>` : `<div class="empty-state"><h3>No bookings in this view</h3><p>New booking requests will appear here.</p></div>`}</div>`);
}

async function renderAdmin(route) {
  const subroute = route.split("/")[1] || "dashboard";
  const label = {
    dashboard: "Overview", providers: "Provider approvals", users: "User management",
    services: "Service management", categories: "Category management",
    bookings: "Booking management", reviews: "Review moderation",
  }[subroute];
  if (!label) {
    dynamicShell("Administration", "Page unavailable", "Choose a section from the administration workspace.", adminNavigation());
    return;
  }
  const nav = adminNavigation();
  if (subroute === "dashboard") {
    const response = await api("/admin/dashboard");
    const stats = response.data.stats;
    const activity = { Customers: stats.customers, Providers: stats.providers, Services: stats.services, Bookings: stats.bookings };
    const maxActivity = Math.max(1, ...Object.values(activity));
    dynamicShell("Administration", "ServiceHub overview", "A live snapshot of platform activity.", `${nav}<div class="admin-content"><div class="dashboard-grid admin-stats">${Object.entries({ ...activity, "Pending providers": stats.pending_providers, "Pending bookings": stats.pending_bookings, Reviews: stats.reviews }).map(([name, value]) => `<article class="dashboard-card"><p class="eyebrow">${name}</p><strong>${Number(value)}</strong><span>Current total</span></article>`).join("")}</div><section class="admin-chart"><h2>Platform activity</h2>${Object.entries(activity).map(([name, value]) => `<div class="chart-row"><span>${name}</span><progress max="${maxActivity}" value="${Number(value)}">${Number(value)}</progress><strong>${Number(value)}</strong></div>`).join("")}</section></div>`);
    return;
  }
  if (subroute === "providers") {
    const response = await api("/admin/providers?status=pending");
    const items = response.data.providers;
    dynamicShell("Administration", label, "Approve or reject new provider applications.", `${nav}${items.length ? `<div class="manage-list">${items.map((item) => `<article class="manage-item"><div><span class="category-pill">${Number(item.experience_years)} years experience</span><h3>${escapeHtml(item.business_name)}</h3><p>${escapeHtml(item.user.full_name)} · ${escapeHtml(item.user.email)}</p><p>${escapeHtml(item.description)}</p></div><div class="manage-item-actions"><button class="button button-primary small-action" data-action="provider-approval" data-id="${item.id}" data-status="approved" type="button">Approve</button><button class="button button-quiet small-action is-danger" data-action="provider-approval" data-id="${item.id}" data-status="rejected" type="button">Reject</button></div></article>`).join("")}</div>` : `<div class="empty-state"><h3>All caught up</h3><p>There are no pending provider applications.</p></div>`}`);
    return;
  }
  if (subroute === "users") {
    const params = new URLSearchParams(window.location.hash.split("?")[1] || "");
    const role = params.get("role") || "";
    const active = params.get("active") || "";
    const response = await api(`/admin/users${params.toString() ? `?${params}` : ""}`);
    dynamicShell("Administration", label, "Filter account types and manage platform access.", `${nav}<div class="admin-content"><div class="filter-row"><div class="filter-controls"><label>Account type<select data-user-filter="role"><option value="">All account types</option>${["customer", "provider", "admin"].map((item) => `<option value="${item}" ${role === item ? "selected" : ""}>${item}</option>`).join("")}</select></label><label>Access status<select data-user-filter="active"><option value="">All accounts</option><option value="true" ${active === "true" ? "selected" : ""}>Active</option><option value="false" ${active === "false" ? "selected" : ""}>Inactive</option></select></label></div></div>${response.data.users.length ? `<div class="data-table-wrap"><table class="data-table"><thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Access</th><th>Action</th></tr></thead><tbody>${response.data.users.map((user) => `<tr><td>${escapeHtml(user.full_name)}</td><td>${escapeHtml(user.email)}</td><td>${escapeHtml(user.role)}</td><td>${user.is_active ? "Active" : "Inactive"}</td><td><button class="button button-quiet small-action" data-action="user-active" data-id="${user.id}" data-active="${!user.is_active}" type="button">${user.is_active ? "Deactivate" : "Activate"}</button></td></tr>`).join("")}</tbody></table></div>` : `<div class="empty-state"><h3>No matching accounts</h3><p>Try a different role or access filter.</p></div>`}</div>`);
    return;
  }
  if (subroute === "services") {
    const response = await api("/admin/services");
    dynamicShell("Administration", label, "Control publication of service listings.", `${nav}<div class="manage-list">${response.data.services.map((item) => `<article class="manage-item"><div><span class="category-pill">${escapeHtml(item.category.name)}</span><h3>${escapeHtml(item.title)}</h3><p>${escapeHtml(item.provider.business_name)} · ${escapeHtml(formatPrice(item.price))}</p></div><div class="manage-item-actions">${statusPill(item.is_available ? "published" : "draft")}<button class="button button-quiet small-action" data-action="service-visibility" data-id="${item.id}" data-visible="${!item.is_available}" type="button">${item.is_available ? "Unpublish" : "Publish"}</button></div></article>`).join("") || `<div class="empty-state"><h3>No services yet</h3></div>`}</div>`);
    return;
  }
  if (subroute === "categories") {
    const response = await api("/admin/categories");
    dynamicShell("Administration", label, "Add, rename, and activate or deactivate categories.", `${nav}<form class="form-card category-create-form" data-dynamic-form="category"><label>Category name<input name="name" maxlength="100" required></label><label>Description<input name="description" maxlength="5000"></label><button class="button button-primary" type="submit">Add category</button></form><div class="manage-list">${response.data.categories.map((item) => `<article class="manage-item"><div><h3>${escapeHtml(item.name)}</h3><p>${escapeHtml(item.description || "")}</p></div><div class="manage-item-actions"><button class="button button-quiet small-action" data-action="category-edit" data-id="${item.id}" data-name="${escapeHtml(item.name)}" type="button">Rename</button><button class="button button-quiet small-action" data-action="category-active" data-id="${item.id}" data-active="${!item.is_active}" type="button">${item.is_active ? "Deactivate" : "Activate"}</button></div></article>`).join("") || `<div class="empty-state"><h3>No categories found</h3></div>`}</div>`);
    return;
  }
  if (subroute === "bookings") {
    const status = new URLSearchParams(window.location.hash.split("?")[1] || "").get("status") || "";
    const response = await api(`/admin/bookings${status ? `?status=${encodeURIComponent(status)}` : ""}`);
    dynamicShell("Administration", label, "Monitor booking activity across ServiceHub.", `${nav}<div class="filter-row"><label>Filter by status<select data-booking-filter><option value="">All bookings</option>${["pending", "accepted", "rejected", "cancelled", "completed"].map((item) => `<option ${status === item ? "selected" : ""} value="${item}">${item}</option>`).join("")}</select></label></div><div class="booking-list">${response.data.bookings.map((item) => bookingMarkup(item, "admin")).join("") || `<div class="empty-state"><h3>No bookings found</h3></div>`}</div>`);
    return;
  }
  const response = await api("/admin/reviews");
  dynamicShell("Administration", label, "Remove reviews that violate platform guidelines.", `${nav}<div class="review-admin-list">${response.data.reviews.map((item) => `<article class="review-card"><div class="review-stars">${"★".repeat(item.rating)}${"☆".repeat(5 - item.rating)}</div><p>${escapeHtml(item.comment || "No written feedback.")}</p><strong>${escapeHtml(item.customer_name)} · ${escapeHtml(item.provider_name)}</strong><span>Booking #${Number(item.booking_id)}</span><button class="button button-quiet small-action is-danger" data-action="review-remove" data-id="${item.id}" type="button">Remove review</button></article>`).join("") || `<div class="empty-state"><h3>No reviews yet</h3></div>`}</div>`);
}

async function renderDynamicRoute(route) {
  const path = route.split("?")[0];
  try {
    if (path.startsWith("book/")) return await renderNewBooking(path.split("/")[1]);
    if (path === "provider/dashboard") return await renderProviderWorkspaceOverview();
    if (path === "customer/bookings") return await renderCustomerBookings();
    if (path.startsWith("customer/booking/")) {
      const bookingId = path.split("/")[2];
      const response = await api(`/customer/bookings/${encodeURIComponent(bookingId)}`);
      dynamicShell("Customer space", "Booking details", "Your service request and status.", `<div class="booking-list">${bookingMarkup(response.data.booking)}</div><a class="button button-quiet" href="#customer/bookings">Back to bookings</a>`);
      return;
    }
    if (path === "customer/reviews") return await renderCustomerReviewForms();
    if (path === "provider/bookings" || path === "provider/history") return await renderProviderBookings(path);
    if (path.startsWith("provider/booking/")) {
      const response = await api("/provider/bookings");
      const item = response.data.bookings.find((booking) => booking.id === Number(path.split("/")[2]));
      dynamicShell("Provider workspace", "Booking details", "Request details and status.", `${providerNavigation()}<div class="provider-booking-content">${item ? `<div class="booking-list">${bookingMarkup(item, "provider")}</div>` : `<div class="empty-state"><h3>Booking not found</h3></div>`}</div>`);
      return;
    }
    if (path.startsWith("admin/")) return await renderAdmin(path);
  } catch (error) {
    dynamicShell("ServiceHub", "We couldn't load this page", error.message, `<div class="state-message state-error" role="alert">${escapeHtml(error.message)}</div><a class="button button-quiet" href="#services">Return to services</a>`);
  }
}

function redirectForRole(user) {
  const route = roleHome(user);
  go(route);
}

async function renderRoute() {
  const routeWithParams = decodeURIComponent(window.location.hash.replace(/^#\/?/, "")) || "services";
  const route = routeWithParams.split("?")[0];
  authDependentRoutePending = false;
  const pieces = route.split("/");
  const isDynamic = route.startsWith("book/")
    || route === "customer/bookings"
    || route === "customer/reviews"
    || route.startsWith("customer/booking/")
    || route === "provider/bookings"
    || route === "provider/dashboard"
    || route === "provider/history"
    || route.startsWith("provider/booking/")
    || route.startsWith("admin/");
  const page = isDynamic
    ? "dynamic"
    : pieces[0] === "services" && pieces.length > 1
    ? "service-detail"
    : pieces[0] === "providers" && pieces.length > 1
      ? "provider-public"
      : pieces[0] === "customer" && pieces[1] === "dashboard"
        ? "customer-dashboard"
        : pieces[0] === "provider" && pieces[1] === "dashboard"
          ? "provider-dashboard"
          : pieces[0] === "customer" && pieces[1] === "profile"
            ? "customer-profile"
            : pieces[0] === "provider" && pieces[1] === "manage"
              ? "provider-manage"
              : route === "auth"
                ? "auth"
                : "services";

  if (page === "auth" && currentUser) {
    redirectForRole(currentUser);
    return;
  }
  if (page === "auth" && !authStatusResolved) {
    authDependentRoutePending = true;
  }

  const requiredRole = page.startsWith("customer-")
    ? "customer"
    : ["provider-dashboard", "provider-manage"].includes(page)
      ? "provider"
      : route.startsWith("book/") || route.startsWith("customer/")
        ? "customer"
        : route.startsWith("provider/")
          ? "provider"
          : route.startsWith("admin/")
            ? "admin"
            : null;
  if (requiredRole && !currentUser) {
    if (!authStatusResolved) {
      authDependentRoutePending = true;
      activatePage("dynamic");
      dynamicShell(
        "Your account",
        "Checking your sign-in status",
        "Your dashboard will open when the session check finishes.",
        `<p class="state-message" role="status">Checking your session...</p>`,
      );
      return;
    }
    if (route.startsWith("book/")) window.sessionStorage.setItem("servicehub-after-login", routeWithParams);
    if (!authStatusError) showToast("Sign in to open your dashboard.", true);
    go("auth");
    return;
  }
  if (requiredRole && currentUser.role !== requiredRole) {
    showToast("This page is not available for your account role.", true);
    redirectForRole(currentUser);
    return;
  }

  activatePage(page);
  if (page === "dynamic") {
    document.querySelector("#dynamicPageContent").innerHTML =
      `<p class="state-message" role="status">Loading your ServiceHub workspace...</p>`;
  }
  if (page === "services") {
    await renderServices();
  } else if (page === "service-detail") {
    try {
      await renderServiceDetails(pieces[1]);
    } catch (error) {
      document.querySelector("#serviceDetailContent").innerHTML =
        `<div class="empty-state"><h3>Service unavailable</h3><p>${escapeHtml(error.message)}</p></div>`;
    }
  } else if (page === "provider-public") {
    try {
      await renderPublicProvider(pieces[1]);
    } catch (error) {
      document.querySelector("#publicProviderContent").innerHTML =
        `<div class="empty-state"><h3>Provider unavailable</h3><p>${escapeHtml(error.message)}</p></div>`;
    }
  } else if (page === "customer-dashboard") {
    await renderCustomerDashboard();
  } else if (page === "provider-dashboard") {
    await renderProviderDashboard();
  } else if (page === "customer-profile") {
    try {
      await renderCustomerProfile();
    } catch (error) {
      showToast(error.message, true);
    }
  } else if (page === "provider-manage") {
    await loadProviderManagement();
  } else if (page === "dynamic") {
    await renderDynamicRoute(routeWithParams);
  }
}

function switchAuthTab(tab) {
  const login = tab === "login";
  document.querySelector("#loginForm").hidden = !login;
  document.querySelector("#registerForm").hidden = login;
  document.querySelectorAll(".auth-tab").forEach((button) => {
    const selected = button.dataset.authTab === tab;
    button.classList.toggle("is-active", selected);
    button.setAttribute("aria-selected", String(selected));
  });
  document.querySelector("#loginError").hidden = true;
  document.querySelector("#registerError").hidden = true;
}

function syncRegistrationRole() {
  const provider = document.querySelector("#registrationRole").value === "provider";
  const fields = document.querySelector("#providerRegistrationFields");
  fields.hidden = !provider;
  for (const name of ["business_name", "description", "experience_years"]) {
    document.querySelector(`#registerForm [name="${name}"]`).required = provider;
  }
}

async function submitLogin(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const errorBox = document.querySelector("#loginError");
  errorBox.hidden = true;
  try {
    const response = await api("/auth/login", {
      method: "POST",
      body: {
        email: form.elements.email.value,
        password: form.elements.password.value,
      },
    });
    authRequestVersion += 1;
    authStatusResolved = true;
    authStatusError = null;
    authDependentRoutePending = false;
    currentUser = response.data.user;
    updateHeader();
    showToast("Signed in successfully.");
    const returnRoute = window.sessionStorage.getItem("servicehub-after-login");
    window.sessionStorage.removeItem("servicehub-after-login");
    if (currentUser.role === "customer" && returnRoute?.startsWith("book/")) {
      go(returnRoute);
    } else {
      redirectForRole(currentUser);
    }
  } catch (error) {
    showFormError(errorBox, error);
  }
}

async function submitRegistration(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const errorBox = document.querySelector("#registerError");
  errorBox.hidden = true;
  const role = document.querySelector("#registrationRole").value;
  const payload = {
    full_name: form.elements.full_name.value,
    email: form.elements.email.value,
    phone: form.elements.phone.value,
    address: form.elements.address.value,
    password: form.elements.password.value,
  };
  if (role === "provider") {
    payload.business_name = form.elements.business_name.value;
    payload.description = form.elements.description.value;
    payload.experience_years = Number(form.elements.experience_years.value);
  }

  try {
    await api(`/auth/register/${role}`, { method: "POST", body: payload });
    showToast("Account created. Sign in to continue.");
    form.reset();
    document.querySelector("#registrationRole").value = "customer";
    syncRegistrationRole();
    switchAuthTab("login");
  } catch (error) {
    showFormError(errorBox, error);
  }
}

async function saveCustomerProfile(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const message = document.querySelector("#customerProfileMessage");
  message.hidden = true;
  try {
    const response = await api("/customer/profile", {
      method: "PATCH",
      body: {
        full_name: form.elements.full_name.value,
        phone: form.elements.phone.value,
        address: form.elements.address.value,
      },
    });
    currentUser = response.data.user;
    updateHeader();
    showMessage(message, "Your profile has been updated.");
  } catch (error) {
    showMessage(message, error.message, true);
  }
}

async function saveProviderProfile(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const message = document.querySelector("#providerProfileMessage");
  message.hidden = true;
  try {
    const response = await api("/provider/profile", {
      method: "PATCH",
      body: {
        business_name: form.elements.business_name.value,
        description: form.elements.description.value,
        experience_years: Number(form.elements.experience_years.value),
      },
    });
    currentProvider = response.data.provider;
    showMessage(message, "Business profile saved.");
  } catch (error) {
    showMessage(message, error.message, true);
  }
}

async function saveService(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const message = document.querySelector("#serviceFormMessage");
  message.hidden = true;
  const payload = {
    title: form.elements.title.value,
    description: form.elements.description.value,
    category_id: Number(form.elements.category_id.value),
    price: form.elements.price.value,
    duration_minutes: Number(form.elements.duration_minutes.value),
    is_available: form.elements.is_available.checked,
  };
  const serviceId = form.dataset.serviceId;
  try {
    await api(
      serviceId ? `/provider/services/${serviceId}` : "/provider/services",
      { method: serviceId ? "PATCH" : "POST", body: payload },
    );
    showToast(serviceId ? "Service updated." : "Service created.");
    resetServiceForm();
    await loadProviderManagement();
  } catch (error) {
    showMessage(message, error.message, true);
  }
}

async function logout() {
  try {
    await api("/auth/logout", { method: "POST", body: {} });
  } catch (error) {
    showToast(error.message, true);
    return;
  }
  currentUser = null;
  currentProvider = null;
  providerServices = [];
  authRequestVersion += 1;
  authStatusResolved = true;
  authStatusError = null;
  authDependentRoutePending = false;
  updateHeader();
  showToast("You have been signed out.");
  go("services");
}

document.querySelector("#searchForm").addEventListener("submit", (event) => {
  event.preventDefault();
  renderServices();
});
document.querySelector("#categoryFilter").addEventListener("change", renderServices);
document.querySelector("#loginForm").addEventListener("submit", submitLogin);
document.querySelector("#registerForm").addEventListener("submit", submitRegistration);
document.querySelector("#registrationRole").addEventListener("change", syncRegistrationRole);
document.querySelector("#customerProfileForm").addEventListener("submit", saveCustomerProfile);
document.querySelector("#providerProfileForm").addEventListener("submit", saveProviderProfile);
document.querySelector("#serviceForm").addEventListener("submit", saveService);
document.querySelector("#cancelServiceEdit").addEventListener("click", resetServiceForm);
document.querySelector("#logoutButton").addEventListener("click", logout);
document.querySelector("#menuToggle").addEventListener("click", (event) => {
  const open = mainNav.classList.toggle("is-open");
  event.currentTarget.setAttribute("aria-expanded", String(open));
});
document.querySelectorAll("[data-auth-tab]").forEach((button) => {
  button.addEventListener("click", () => switchAuthTab(button.dataset.authTab));
});
document.querySelector("#providerServicesList").addEventListener("click", async (event) => {
  const editButton = event.target.closest("[data-edit-service]");
  const deleteButton = event.target.closest("[data-delete-service]");
  if (editButton) {
    const service = providerServices.find(
      (item) => item.id === Number(editButton.dataset.editService),
    );
    if (!service) return;
    const form = document.querySelector("#serviceForm");
    form.dataset.serviceId = service.id;
    form.elements.title.value = service.title;
    form.elements.description.value = service.description;
    form.elements.category_id.value = service.category.id;
    form.elements.price.value = service.price;
    form.elements.duration_minutes.value = service.duration_minutes;
    form.elements.is_available.checked = service.is_available;
    document.querySelector("#serviceFormTitle").textContent = "Edit service";
    document.querySelector("#cancelServiceEdit").hidden = false;
    updatePublishAvailability();
    document.querySelector("#serviceForm").scrollIntoView({ behavior: "smooth" });
  } else if (deleteButton) {
    const serviceId = Number(deleteButton.dataset.deleteService);
    if (!window.confirm("Delete this service listing?")) return;
    try {
      await api(`/provider/services/${serviceId}`, { method: "DELETE" });
      showToast("Service deleted.");
      await loadProviderManagement();
    } catch (error) {
      showToast(error.message, true);
    }
  }
});

document.querySelector("#homeCategories").addEventListener("click", (event) => {
  const retryButton = event.target.closest("[data-retry-categories]");
  if (retryButton) {
    renderHomeCategories({ loading: true });
    loadCategories().catch((error) =>
      showToast(catalogErrorMessage(error, "Categories"), true),
    );
    return;
  }
  const button = event.target.closest("[data-home-category]");
  if (!button) return;
  document.querySelector("#categoryFilter").value = button.dataset.homeCategory;
  document.querySelector("#serviceDirectory").scrollIntoView({ behavior: "smooth" });
  renderServices();
});
document.querySelector("#servicesError").addEventListener("click", (event) => {
  if (event.target.closest("[data-retry-services]")) {
    renderServices();
  }
});
document.querySelector("#featuredServices").addEventListener("click", (event) => {
  if (event.target.closest("[data-retry-services]")) {
    renderServices();
  }
});

document.querySelector("#dynamicPageContent").addEventListener("change", (event) => {
  if (event.target.matches("[data-user-filter]")) {
    const params = new URLSearchParams(window.location.hash.split("?")[1] || "");
    if (event.target.value) params.set(event.target.dataset.userFilter, event.target.value);
    else params.delete(event.target.dataset.userFilter);
    window.location.hash = params.toString() ? `#admin/users?${params}` : "#admin/users";
    return;
  }
  if (!event.target.matches("[data-booking-filter], [data-booking-period]")) return;
  const route = window.location.hash.split("?")[0];
  const params = new URLSearchParams(window.location.hash.split("?")[1] || "");
  const key = event.target.matches("[data-booking-period]") ? "period" : "status";
  if (event.target.value) params.set(key, event.target.value);
  else params.delete(key);
  window.location.hash = params.toString() ? `${route}?${params}` : route;
});

document.querySelector("#dynamicPageContent").addEventListener("submit", async (event) => {
  const form = event.target.closest("[data-dynamic-form]");
  if (!form) return;
  event.preventDefault();
  const message = form.querySelector("[data-form-message]");
  if (message) message.hidden = true;
  try {
    if (form.dataset.dynamicForm === "booking") {
      const localValue = form.elements.scheduled_at.value;
      await api("/customer/bookings", {
        method: "POST",
        body: {
          service_id: Number(form.dataset.serviceId),
          scheduled_at: new Date(localValue).toISOString(),
          customer_notes: form.elements.customer_notes.value,
        },
      });
      showToast("Booking request sent.");
      go("customer/bookings");
    } else if (form.dataset.dynamicForm === "review") {
      await api(`/customer/bookings/${form.dataset.bookingId}/review`, {
        method: "POST",
        body: { rating: Number(form.elements.rating.value), comment: form.elements.comment.value },
      });
      showToast("Thank you for sharing your review.");
      await renderCustomerReviewForms();
    } else if (form.dataset.dynamicForm === "category") {
      await api("/admin/categories", {
        method: "POST",
        body: { name: form.elements.name.value, description: form.elements.description.value },
      });
      showToast("Category created.");
      await loadCategories();
      await renderAdmin("admin/categories");
    }
  } catch (error) {
    if (message) showMessage(message, error.message, true);
    else showToast(error.message, true);
  }
});

document.querySelector("#dynamicPageContent").addEventListener("click", async (event) => {
  const button = event.target.closest("[data-action]");
  if (!button) return;
  const { action, id } = button.dataset;
  try {
    if (action === "sidebar-toggle") {
      const layout = button.closest(".admin-layout, .provider-layout");
      const collapsed = layout.classList.toggle("is-collapsed");
      button.textContent = collapsed ? "Expand" : "Collapse";
      return;
    } else if (action === "cancel-booking") {
      if (!window.confirm("Cancel this booking request?")) return;
      await api(`/customer/bookings/${id}/cancel`, { method: "POST", body: {} });
      showToast("Booking cancelled.");
    } else if (action === "booking-status") {
      await api(`/provider/bookings/${id}`, {
        method: "PATCH",
        body: { status: button.dataset.status },
      });
      showToast(`Booking ${button.dataset.status}.`);
    } else if (action === "provider-approval") {
      await api(`/admin/providers/${id}`, {
        method: "PATCH",
        body: { approval_status: button.dataset.status },
      });
      showToast(`Provider ${button.dataset.status}.`);
    } else if (action === "user-active") {
      await api(`/admin/users/${id}`, {
        method: "PATCH",
        body: { is_active: button.dataset.active === "true" },
      });
      showToast("User access updated.");
    } else if (action === "service-visibility") {
      await api(`/admin/services/${id}`, {
        method: "PATCH",
        body: { is_available: button.dataset.visible === "true" },
      });
      showToast("Service visibility updated.");
    } else if (action === "category-active") {
      await api(`/admin/categories/${id}`, {
        method: "PATCH",
        body: { is_active: button.dataset.active === "true" },
      });
      showToast("Category status updated.");
    } else if (action === "category-edit") {
      const name = window.prompt("New category name:", button.dataset.name);
      if (name === null || !name.trim()) return;
      await api(`/admin/categories/${id}`, {
        method: "PATCH",
        body: { name: name.trim() },
      });
      showToast("Category renamed.");
    } else if (action === "review-remove") {
      if (!window.confirm("Remove this review from ServiceHub?")) return;
      await api(`/admin/reviews/${id}`, { method: "DELETE" });
      showToast("Review removed.");
    }
    await renderRoute();
  } catch (error) {
    showToast(error.message, true);
  }
});

document.querySelector("#themeToggle").addEventListener("click", () => {
  const theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
  document.documentElement.dataset.theme = theme;
  window.localStorage.setItem("servicehub-theme", theme);
  updateHeader();
});

window.addEventListener("hashchange", renderRoute);

function initialize() {
  document.documentElement.dataset.theme = window.localStorage.getItem("servicehub-theme") || "light";
  updateHeader();
  syncRegistrationRole();
  renderHomeCategories({ loading: true });
  renderFeaturedServices([], null, true);
  document.querySelector("#servicesLoading").hidden = false;
  if (!window.location.hash) {
    window.history.replaceState(window.history.state, "", "#services");
  }
  const requestVersion = authRequestVersion;
  startWithPublicRoute({
    renderRoute: () => void renderRoute(),
    authenticate: () => api("/auth/me"),
    onAuthenticated: (response) => {
      if (requestVersion !== authRequestVersion) return;
      currentUser = response.data.user;
      authStatusError = null;
      finishAuthenticationCheck(requestVersion);
    },
    onAuthenticationError: (error) => {
      if (requestVersion !== authRequestVersion) return;
      currentUser = null;
      authStatusError = error instanceof ApiError && error.status !== 401 ? error : null;
      if (authStatusError) {
        showToast(
          "Could not verify your sign-in status. Public pages remain available; please try signing in again.",
          true,
        );
      }
      finishAuthenticationCheck(requestVersion);
    },
  });
  loadCategories().catch((error) => {
    showToast(catalogErrorMessage(error, "Categories"), true);
  });
}

function finishAuthenticationCheck(requestVersion) {
  if (requestVersion !== authRequestVersion) return;
  authStatusResolved = true;
  updateHeader();
  if (authDependentRoutePending) {
    authDependentRoutePending = false;
    void renderRoute();
  }
}

initialize();
