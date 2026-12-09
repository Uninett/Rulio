/*
====================================================================
CSRF Token
====================================================================
*/

function getCsrfToken() {
    const cookieValue = document.cookie
        .split(";")
        .map((cookie) => cookie.trim())
        .find((cookie) => cookie.startsWith("csrftoken="));

    if (!cookieValue) return "";

    return decodeURIComponent(cookieValue.split("=")[1]);
}
