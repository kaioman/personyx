document.addEventListener("DOMContentLoaded", () => {
    const grid = document.getElementById("imageGrid");
    
    // グリッドが無ければ処理を抜ける
    if (!grid) return;

    const ITEMS_PER_PAGE = parseInt(grid.dataset.itemsPerPage, 10) || 24;
    const loadMoreBtn = document.getElementById("loadMoreBtn");
    const modal = document.getElementById("imageDetailModal");
    const modalImg = document.getElementById("modalImage");
    const modalClose = document.getElementById("modalClose");
    const downloadBtn = document.getElementById("downloadBtn");

    const setGalleryImageState = (image, state) => {
        const wrapper = image.closest(".image-wrapper");
        if (!wrapper) return;

        wrapper.classList.remove("is-loading", "is-loaded", "has-error");
        wrapper.classList.add(state);
    };

    grid.querySelectorAll(".image-wrapper img").forEach((image) => {
        image.addEventListener("load", () => setGalleryImageState(image, "is-loaded"));
        image.addEventListener("error", () => setGalleryImageState(image, "has-error"));
        
        if (image.complete) {
            setGalleryImageState(
                image,
                image.naturalWidth > 0 ? "is-loaded" : "has-error"
            );
        }
    });

    const setModalImageState = (state) => {
        if (!modal) return;

        modal.classList.remove("is-loading", "is-loaded", "has-error");
        modal.classList.add(state);
    };

    if (modalImg) {
        modalImg.addEventListener("load", () => setModalImageState("is-loaded"));
        modalImg.addEventListener("error", () => setModalImageState("has-error"));
    }
    
    // load moreボタン
    if (loadMoreBtn) {
        loadMoreBtn.addEventListener("click", () => {
            const hiddenCards = grid.querySelectorAll(".gallery-card.hidden-card");
            
            for (let i = 0; i < Math.min(ITEMS_PER_PAGE, hiddenCards.length); i++) {
                hiddenCards[i].classList.remove("hidden-card");
            }

            if (grid.querySelectorAll(".gallery-card.hidden-card").length === 0) {
                loadMoreBtn.parentElement.style.display = "none";
            }
        });
    }

    // グリッド内イベントデリゲーション
    grid.addEventListener("click", async (e) => {
        const card = e.target.closest(".gallery-card");
        if (!card) return;

        if (e.target.classList.contains("info-trigger-btn")) {
            e.stopPropagation();
            const overlay = card.querySelector(".meta-overlay");
            overlay.classList.add("active");
            return;
        }

        if (e.target.classList.contains("close-overlay-btn")) {
            e.stopPropagation();
            const overlay = card.querySelector(".meta-overlay");
            overlay.classList.remove("active");
            return;
        }
        
        const copyButton = e.target.closest(".copy-workflow-btn");
        if (copyButton) {
            e.stopPropagation();
            try {
                const workflow = JSON.parse(card.dataset.workflow);
                if (workflow === null) {
                    throw new Error("Workflow metadata is not available");
                }

                const workflowJson = typeof workflow === "string" ? workflow : JSON.stringify(workflow, null, 2);
                await navigator.clipboard.writeText(workflowJson);
                copyButton.textContent = "Copied!";
                window.setTimeout(() => {
                    copyButton.textContent = "Copy";
                }, 1500);
            } catch (error) {
                console.error("Failed to copy workflow JSON:", error);
                copyButton.textContent = "Copy failed";
                window.setTimeout(() => {
                    copyButton.textContent = "Copy";
                }, 1500);
            }
            return;
        }

        if (e.target.classList.contains("preview-btn") || !e.target.closest(".meta-overlay")){
            const imgElement = card.querySelector(".image-wrapper img");
            if (imgElement && modalImg && downloadBtn && modal) {
                const fullImageUrl = imgElement.dataset.fullSrc;
                setModalImageState("is-loading");
                modalImg.setAttribute("src", fullImageUrl);
                downloadBtn.setAttribute("href", fullImageUrl);
                downloadBtn.setAttribute("download", imgElement.dataset.fullFilename);
                modal.style.display = "flex";
            }
        }
    });

    const closeModal = () => {
        if (modal && modalImg) {
            modal.style.display = "none";
            modal.classList.remove("is-loading", "is-loaded", "has-error");
            modalImg.removeAttribute("src");
        }
    }

    if (modalClose) {
        modalClose.addEventListener("click", closeModal);
    }
    if (modal) {
        modal.addEventListener("click", (e) => {
            if (e.target === modal) {
                closeModal();
            }
        });
    }

});