using System.Net;
using System.Net.Http.Headers;
using System.Net.Http.Json;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using EasyNetQ;
using Shared.Contracts.Events;
using UserProfile.Api.Messaging;

var key = Required("AuthenticationProviderKey");
var connection = Required("RabbitMq__ConnectionString");
var userId = Guid.NewGuid();
var messageId = Guid.NewGuid();
var postedAt = DateTime.UtcNow;
using var http = new HttpClient
{
    BaseAddress = new Uri("http://127.0.0.1:8082"),
    Timeout = TimeSpan.FromSeconds(15)
};

const string profiles = "/api/user-profiles";
var profile = $"{profiles}/{userId}";
using (var response = await http.GetAsync(profiles))
    Expect(response, HttpStatusCode.Unauthorized);

http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue(
    "Bearer", Token(key, userId, "profile.write"));
using (var response = await http.PostAsJsonAsync(profiles, new
{
    userId, displayName = "Kubernetes lab", bio = "Temporary profile"
}))
    Expect(response, HttpStatusCode.Created);

try
{
    http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue(
        "Bearer", Token(key, userId, "profile.read"));
    using var response = await http.GetAsync(profile);
    Expect(response, HttpStatusCode.OK);
    using var document = JsonDocument.Parse(await response.Content.ReadAsStringAsync());
    if (document.RootElement.GetProperty("userId").GetGuid() != userId ||
        document.RootElement.GetProperty("displayName").GetString() != "Kubernetes lab")
        throw new InvalidOperationException("The returned profile did not match the request.");
    Console.WriteLine("HTTP: anonymous access rejected, profile created and read through the Service.");

    using var timeout = new CancellationTokenSource(TimeSpan.FromSeconds(60));
    using var bus = RabbitHutch.CreateBus(connection);
    var client = new EasyNetQMessageClient(bus);
    var result = new TaskCompletionSource<UserProfileActivityUpdatedEvent>(
        TaskCreationOptions.RunContinuationsAsynchronously);
    var subscriptionId = $"week49-check-{messageId:N}";
    Console.WriteLine($"Verification subscription: {subscriptionId}");
    using var subscription = await client.SubscribeAsync<UserProfileActivityUpdatedEvent>(
        subscriptionId, message =>
        {
            if (message.MessageId == messageId)
                result.TrySetResult(message);
            return Task.CompletedTask;
        }, timeout.Token);

    await client.PublishAsync(new MessagePostedEvent
    {
        MessageId = messageId,
        ChannelId = Guid.NewGuid(),
        AuthorId = userId,
        Content = "Kubernetes lab",
        PostedAt = postedAt
    }, timeout.Token);

    var activity = await result.Task.WaitAsync(timeout.Token);
    if (activity.UserId != userId || activity.MessageCount != 1 ||
        activity.LastMessageAt != postedAt)
        throw new InvalidOperationException("The activity event did not match the published message.");
    Console.WriteLine($"RabbitMQ: matching activity event received for {messageId}.");
}
finally
{
    http.DefaultRequestHeaders.Authorization = new AuthenticationHeaderValue(
        "Bearer", Token(key, userId, "profile.write"));
    using var response = await http.DeleteAsync(profile);
    Expect(response, HttpStatusCode.NoContent);
    Console.WriteLine("Temporary profile removed.");
}

static string Required(string name) =>
    Environment.GetEnvironmentVariable(name) is { Length: > 0 } value
        ? value : throw new InvalidOperationException($"{name} is missing.");

static void Expect(HttpResponseMessage response, HttpStatusCode status)
{
    if (response.StatusCode != status)
        throw new InvalidOperationException($"Expected {(int)status}, got {(int)response.StatusCode}.");
}

static string Token(string key, Guid subject, string scope)
{
    static string Encode(byte[] bytes) =>
        Convert.ToBase64String(bytes).TrimEnd('=').Replace('+', '-').Replace('/', '_');

    var header = Encode(System.Text.Json.JsonSerializer.SerializeToUtf8Bytes(new { alg = "HS256", typ = "JWT" }));
    var payload = Encode(System.Text.Json.JsonSerializer.SerializeToUtf8Bytes(new
    {
        sub = subject.ToString(), role = "admin", scope,
        exp = DateTimeOffset.UtcNow.AddMinutes(10).ToUnixTimeSeconds()
    }));
    var input = $"{header}.{payload}";
    var signature = HMACSHA256.HashData(Encoding.UTF8.GetBytes(key), Encoding.UTF8.GetBytes(input));
    return $"{input}.{Encode(signature)}";
}
