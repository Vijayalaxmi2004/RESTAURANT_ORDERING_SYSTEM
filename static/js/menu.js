const cart = new Map();
const rupees = value => "₹" + Number(value).toFixed(2);

function addToCart(id, name, price) {
  const current = cart.get(id);
  cart.set(id, {id, name, price: Number(price), quantity: current ? current.quantity + 1 : 1});
  renderCart();
  const count = document.getElementById("cart-count");
  count.classList.add("bump");
  setTimeout(() => count.classList.remove("bump"), 250);
}
function changeQuantity(id, amount) {
  const item = cart.get(id);
  if (!item) return;
  item.quantity += amount;
  if (item.quantity <= 0) cart.delete(id);
  renderCart();
}
function cartTotal() {
  return [...cart.values()].reduce((sum, item) => sum + item.price * item.quantity, 0);
}
function renderCart() {
  const items = [...cart.values()];
  const count = items.reduce((sum, item) => sum + item.quantity, 0);
  document.getElementById("cart-count").textContent = count;
  document.getElementById("cart-total").textContent = rupees(cartTotal());
  document.getElementById("checkout-total").textContent = rupees(cartTotal());
  const holder = document.getElementById("cart-items");
  if (!items.length) {
    holder.innerHTML = '<div class="empty-cart">Your cart is waiting for something delicious.</div>';
    return;
  }
  holder.innerHTML = items.map(item => `
    <div class="cart-line">
      <div class="cart-line-info"><b>${escapeHtml(item.name)}</b><small>${rupees(item.price)} each</small></div>
      <div class="qty-control"><button onclick="changeQuantity(${item.id},-1)">−</button><span>${item.quantity}</span><button onclick="changeQuantity(${item.id},1)">+</button></div>
      <strong>${rupees(item.price * item.quantity)}</strong>
    </div>`).join("");
}
function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, ch => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#039;'}[ch]));
}
function openCart() {
  document.getElementById("cart-overlay").classList.add("show");
  document.getElementById("cart-drawer").classList.add("show");
}
function closeCart() {
  document.getElementById("cart-overlay").classList.remove("show");
  document.getElementById("cart-drawer").classList.remove("show");
}
function showCheckout() {
  if (!cart.size) return;
  closeCart();
  document.getElementById("checkout-total").textContent = rupees(cartTotal());
  document.getElementById("checkout-modal").classList.add("show");
}
function hideCheckout() {
  document.getElementById("checkout-modal").classList.remove("show");
}
document.querySelectorAll(".category-chip").forEach(button => {
  button.addEventListener("click", () => {
    document.querySelectorAll(".category-chip").forEach(b => b.classList.remove("active"));
    button.classList.add("active");
    const category = button.dataset.category;
    document.querySelectorAll(".food-card").forEach(card => {
      card.style.display = category === "All" || card.dataset.category === category ? "" : "none";
    });
  });
});

const checkoutForm = document.getElementById("checkout-form");
checkoutForm?.addEventListener("submit", async event => {
  event.preventDefault();
  const message = document.getElementById("checkout-message");
  const button = document.getElementById("place-order-btn");
  message.textContent = "";
  button.disabled = true;
  button.textContent = "Please wait...";
  const payload = {
    customer_name: document.getElementById("customer-name").value.trim(),
    table_number: document.getElementById("table-number").value.trim(),
    payment_method: document.getElementById("payment-method").value,
    cart: [...cart.values()].map(item => ({id:item.id, quantity:item.quantity}))
  };
  try {
    const response = await fetch("/checkout", {
      method: "POST", headers: {"Content-Type":"application/json"}, body: JSON.stringify(payload)
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Unable to place order.");
    if (data.payment_method === "Razorpay") {
      await loadRazorpay();
      const options = {
        key: data.razorpay_key, amount: Math.round(data.total * 100), currency: "INR",
        name: "Saffron & Stone", description: "Restaurant order #" + data.order_id,
        order_id: data.razorpay_order_id, prefill: {name: data.customer_name},
        handler: async function (payment) {
          const verify = await fetch("/api/payment/verify", {
            method:"POST", headers:{"Content-Type":"application/json"},
            body:JSON.stringify({...payment, order_id:data.order_id})
          });
          const verified = await verify.json();
          if (!verify.ok) { message.textContent = verified.error || "Payment verification failed."; return; }
          cart.clear();
          window.location.href = "/order/" + data.order_id;
        },
        modal: { ondismiss: () => { message.textContent = "Payment was not completed. Your order is pending."; button.disabled = false; button.textContent = "Place order →"; } },
        theme: {color:"#b56b43"}
      };
      new Razorpay(options).open();
    } else {
      cart.clear();
      window.location.href = "/order/" + data.order_id;
    }
  } catch (error) {
    message.textContent = error.message;
    button.disabled = false;
    button.innerHTML = 'Place order <span>→</span>';
  }
});
function loadRazorpay() {
  return new Promise((resolve, reject) => {
    if (window.Razorpay) return resolve();
    const script = document.createElement("script");
    script.src = "https://checkout.razorpay.com/v1/checkout.js";
    script.onload = resolve;
    script.onerror = () => reject(new Error("Could not load the payment gateway."));
    document.body.appendChild(script);
  });
}
renderCart();
