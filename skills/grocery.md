# Procedure: build a grocery cart on Instacart (version 3)

Trigger: the user asks to order or buy groceries, or shows a list or message with items.
Parameters: items with quantities, store (usual store from memory, else ask), substitutions.

The idea: buy what this household always buys. Past orders say how many and which brand; searching is only for what isn't there.

Steps
1. Get the list: from the user's words, or from view_photo if they showed it through the camera. Write it down as item, size, quantity. Leave
   the quantity open where the user didn't state one.
2. Open instacart.com in Google Chrome with the account already signed in. If a sign-in page appears, stop and ask the user to sign in
   (Beluga never types passwords).
3. Choose the store: the one the user named, else a saved preference, else ask "Which store today?".
4. Usual quantities: open the order history (Your orders) and look through the last few orders, from this store if there are any. For each item
   on the list without a quantity, note the number they order most often. This is their own order history, so using it as the default is right
   here; a quantity they said today wins. If an item isn't in any past order, use 1 and mark it "assumed 1".
5. Buy It Again: go to the store's Buy It Again page and work down it once from the top. On each screenful, look for every item still on the list,
   not just the next one. When one is there, add that product, the brand they bought before, and set the usual quantity. Then scroll and go on until
   the list is finished or the page ends. Don't search for anything yet.
6. The rest: search the store for each item that wasn't there, and choose a result marked "Buy it again" (bought before). Only if none is marked,
   take the closest match to the saved preferences, and tell the user at the end that it's new. If nothing matches, note it and move on.
7. When several products fit the same item and have been bought before: saved food preferences decide first. If they are otherwise identical, take the
   cheaper one, by price per ounce or per piece when the sizes differ.
8. After each item, check that the stepper (or the cart count) shows the number you want before moving on; if it doesn't, try once more. Never add
   an item twice: what is already in the cart counts.
9. Open the cart and read back the line items with prices and the subtotal. Compare it with the list, and add what is missing.
10. STOP at the cart. Never click Checkout, Place order, or change payment, address or tip. If the user asks to place the order, say that this
    version only builds the cart.
11. Finish with: items added, new products they haven't bought before, items not found, quantities that were assumed, and the cart subtotal.
