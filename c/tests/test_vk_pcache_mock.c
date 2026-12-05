/* Cache-save failure paths without a Vulkan device. The real implementation is
 * included, and only its driver entry points are replaced. In particular, Mesa
 * 26.2.4 wrote a 32-byte header but returned 20: never replace a valid disk cache
 * with that short result, even when the driver reports VK_SUCCESS. */
#include "../backend_vulkan.c"
#include <assert.h>

static const VkPhysicalDevice phys = (VkPhysicalDevice)(uintptr_t)1;
static const VkDevice dev = (VkDevice)(uintptr_t)2;
static const VkPipelineCache cache = (VkPipelineCache)(uintptr_t)3;
static VkPhysicalDeviceProperties props;
static uint8_t payload[64], previous[64];
static size_t queried, returned;
static VkResult query_result, data_result;
static int queries, reads, destroyed;

static VKAPI_ATTR void VKAPI_CALL mock_properties(VkPhysicalDevice p, VkPhysicalDeviceProperties *out) {
    assert(p == phys);
    *out = props;
}
static VKAPI_ATTR VkResult VKAPI_CALL mock_create(VkDevice d, const VkPipelineCacheCreateInfo *ci,
                                                 const VkAllocationCallbacks *alloc, VkPipelineCache *out) {
    (void)alloc;
    assert(d == dev && !ci->initialDataSize && !ci->pInitialData);
    *out = cache;
    return VK_SUCCESS;
}
static VKAPI_ATTR void VKAPI_CALL mock_destroy(VkDevice d, VkPipelineCache pc, const VkAllocationCallbacks *alloc) {
    (void)alloc;
    assert(d == dev && pc == cache);
    destroyed++;
}
static VKAPI_ATTR VkResult VKAPI_CALL mock_data(VkDevice d, VkPipelineCache pc, size_t *n, void *data) {
    assert(d == dev && pc == cache);
    if (!data) {
        queries++;
        *n = queried;
        return query_result;
    }
    reads++;
    assert(*n == queried);
    /* A bogus returned size must not make the mock itself overrun the buffer. */
    size_t written = *n < sizeof payload ? *n : sizeof payload;
    memcpy(data, payload, written);
    *n = returned;
    return data_result;
}
static void reset_driver(size_t capacity, size_t actual) {
    queried = capacity; returned = actual;
    query_result = data_result = VK_SUCCESS;
    queries = reads = 0;
    memset(payload, 0xa5, sizeof payload);
    uint32_t h[4] = {32, VK_PIPELINE_CACHE_HEADER_VERSION_ONE, props.vendorID, props.deviceID};
    memcpy(payload, h, sizeof h);
    memcpy(payload + 16, props.pipelineCacheUUID, VK_UUID_SIZE);
}
static void put(const char *path, const void *data, size_t n) {
    FILE *f = fopen(path, "wb");
    assert(f && fwrite(data, 1, n, f) == n && fclose(f) == 0);
}
static void expect_file(const char *path, const void *expected, size_t n) {
    uint8_t actual[80];
    FILE *f = fopen(path, "rb");
    assert(f && fread(actual, 1, sizeof actual, f) == n && !memcmp(actual, expected, n));
    assert(fclose(f) == 0);
}
static void expect_preserved(int i, const char *name) {
    put(g_pc[i].path, previous, sizeof previous);
    g_pc[i].dirty = 1;
    pc_save(i);
    assert(g_pc[i].dirty);   /* a failed save cannot claim the cache is clean */
    expect_file(g_pc[i].path, previous, sizeof previous);
    char tmp[1100];
    snprintf(tmp, sizeof tmp, "%s.%ld.tmp", g_pc[i].path, (long)getpid());
    struct stat st;
    assert(stat(tmp, &st) != 0);
    printf("test_vk_pcache_mock: preserved existing file: %s\n", name);
}

int main(void) {
    char dir[] = "/tmp/coli-vkpc-mock-XXXXXX";
    assert(mkdtemp(dir));
    setenv("COLI_VK_PIPELINE_CACHE", dir, 1);
    props.vendorID = 0x10005; props.deviceID = 7;
    for (unsigned b = 0; b < VK_UUID_SIZE; b++) props.pipelineCacheUUID[b] = (uint8_t)(b + 1);
    coli_vkGetPhysicalDeviceProperties = mock_properties;
    coli_vkCreatePipelineCache = mock_create;
    coli_vkDestroyPipelineCache = mock_destroy;
    coli_vkGetPipelineCacheData = mock_data;
    pc_open(phys, dev);
    int i = pc_find(dev);
    assert(i >= 0 && g_pc[i].path[0]);
    reset_driver(32, 32);
    memcpy(previous, payload, sizeof previous);

    g_pc[i].dirty = 1;
    pc_save(i);
    assert(!g_pc[i].dirty && queries == 1 && reads == 1);
    expect_file(g_pc[i].path, payload, 32);

    /* The query is a maximum: a complete smaller result remains valid. */
    reset_driver(64, 32);
    g_pc[i].dirty = 1;
    pc_save(i);
    assert(!g_pc[i].dirty);
    expect_file(g_pc[i].path, payload, 32);

    reset_driver(32, 20);
    expect_preserved(i, "Mesa 26.2.4 returned 20 after writing its 32-byte header");
    reset_driver(32, 64);
    expect_preserved(i, "returned length exceeds allocated capacity");
    reset_driver(20, 20);
    expect_preserved(i, "size query is shorter than the header");
    assert(reads == 0);
    reset_driver(PC_MAX_BYTES + 1, 32);
    expect_preserved(i, "size query exceeds the allocation limit");
    assert(reads == 0);
    reset_driver(32, 32); query_result = VK_ERROR_OUT_OF_HOST_MEMORY;
    expect_preserved(i, "size-query failure");
    assert(reads == 0);
    reset_driver(32, 32); data_result = VK_ERROR_OUT_OF_DEVICE_MEMORY;
    expect_preserved(i, "data-query failure");
    reset_driver(32, 32); data_result = VK_INCOMPLETE;
    expect_preserved(i, "incomplete data query");
    reset_driver(32, 32); payload[0] = 20;
    expect_preserved(i, "header length below version-one minimum");
    reset_driver(32, 32); payload[0] = 64;
    expect_preserved(i, "header length exceeds returned data");
    reset_driver(64, 64); payload[0] = 64;
    expect_preserved(i, "version-one header length must be exactly 32");
    reset_driver(32, 32); payload[4] = 2;
    expect_preserved(i, "unknown header version");
    reset_driver(32, 32); payload[8] ^= 1;
    expect_preserved(i, "different vendor");
    reset_driver(32, 32); payload[12] ^= 1;
    expect_preserved(i, "different device");
    reset_driver(32, 32); payload[16] ^= 1;
    expect_preserved(i, "different driver UUID");

    /* A later successful full save still works after every rejection. */
    reset_driver(64, 64);
    g_pc[i].dirty = 1;
    pc_save(i);
    assert(!g_pc[i].dirty);
    expect_file(g_pc[i].path, payload, sizeof payload);
    assert(remove(g_pc[i].path) == 0);
    pc_close(dev);
    assert(destroyed == 1 && pc_find(dev) < 0);
    assert(rmdir(dir) == 0);
    puts("test_vk_pcache_mock: 17 save scenarios passed");
    return 0;
}
